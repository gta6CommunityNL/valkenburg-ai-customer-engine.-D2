from uuid import uuid4, UUID
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from app.db import get_db, SessionLocal
from app.models import Run, Approval, Persona, Finding
from app.config import settings
from app.schemas import RunCreate, ApprovalDecision
from app.services.runner import execute_run
from app.services.analytics import ga4_status, gsc_status, fetch_ga4_summary, fetch_gsc_summary
from app.auth import WorkspaceMember, get_workspace_member, require_roles
from app.local_dev import bootstrap_local_database

@app.on_event("startup")
def initialize_local_prototype():
    if settings.app_env == "local":
        bootstrap_local_database()

app = FastAPI(title="AI Website Optimization Platform — Import API", version="0.3.0")

cors_origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-ID"],
    max_age=600,
)

@app.get("/health")
def health():
    return {"status": "ok", "environment": settings.app_env, "production_write_access": False}

def workspace_analytics_is_configured(member: WorkspaceMember) -> bool:
    # Legacy environment credentials belong only to the explicitly configured
    # primary workspace. Never reuse them for another tenant.
    return member.workspace_id == settings.vv_workspace_id


def workspace_analytics_status(member: WorkspaceMember, status_fn):
    if not workspace_analytics_is_configured(member):
        return {"source": status_fn()["source"], "status": "not_connected_for_workspace", "mode": "aggregate_read_only"}
    return status_fn()


@app.get("/api/status")
def status(member: WorkspaceMember = Depends(get_workspace_member)):
    return {"ga4": workspace_analytics_status(member, ga4_status),
            "search_console": workspace_analytics_status(member, gsc_status),
            "workspace_id": member.workspace_id,
            "production_mode": "read_only",
            "scan_target": "staging_only", "staging_url_configured": bool(settings.staging_base_url),
            "website_import_enabled": bool(settings.supabase_url and settings.supabase_publishable_key and settings.supabase_service_role_key),
            "snapshot_storage": "private_supabase_storage" if settings.supabase_url and settings.supabase_service_role_key else "not_configured"}

@app.get("/api/personas")
def personas(member: WorkspaceMember = Depends(get_workspace_member), db: Session = Depends(get_db)):
    return [{"id": p.id, "name": p.name, "language": p.language, "profile": p.profile}
            for p in db.query(Persona).filter_by(workspace_id=member.workspace_id, active=True).all()]

@app.post("/api/runs")
def create_run(payload: RunCreate, background: BackgroundTasks, member: WorkspaceMember = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    try:
        settings.assert_staging_target(str(payload.target_url))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    run = Run(id=str(uuid4()), workspace_id=member.workspace_id, target_url=str(payload.target_url),
              target_environment="staging", mode="read_only", status="queued", created_at=datetime.now(timezone.utc))
    db.add(run)
    db.commit()
    db.refresh(run)
    background.add_task(run_background, run.id)
    return {"id": run.id, "status": run.status, "mode": "read_only", "target_environment": "staging"}

def run_background(run_id):
    db = SessionLocal()
    try:
        import asyncio
        asyncio.run(execute_run(db, run_id))
    finally:
        db.close()

@app.get("/api/runs")
def list_runs(member: WorkspaceMember = Depends(get_workspace_member), db: Session = Depends(get_db)):
    return [{"id": r.id, "target_url": r.target_url, "status": r.status, "created_at": r.created_at, "summary": r.summary}
            for r in db.query(Run).filter_by(workspace_id=member.workspace_id).order_by(Run.created_at.desc()).limit(50).all()]

@app.get("/api/runs/{run_id}")
def get_run(run_id: str, member: WorkspaceMember = Depends(get_workspace_member), db: Session = Depends(get_db)):
    r = db.query(Run).filter_by(id=run_id, workspace_id=member.workspace_id).first()
    if not r:
        raise HTTPException(404, "Run not found")
    findings = db.query(Finding).filter_by(run_id=r.id).all()
    return {"id": r.id, "status": r.status, "summary": r.summary,
            "findings": [{"title": f.title, "category": f.category, "severity": f.severity, "url": f.page_url,
                          "evidence": f.evidence, "recommendation": f.recommendation,
                          "confidence": float(f.confidence or 0)} for f in findings]}

@app.get("/api/analytics/ga4")
def ga4(member: WorkspaceMember = Depends(get_workspace_member)):
    if not workspace_analytics_is_configured(member):
        return {"status": "not_connected_for_workspace", "rows": []}
    try:
        return fetch_ga4_summary()
    except Exception as exc:
        raise HTTPException(502, f"GA4 read failed: {str(exc)[:200]}")

@app.get("/api/analytics/search-console")
def search_console(member: WorkspaceMember = Depends(get_workspace_member)):
    if not workspace_analytics_is_configured(member):
        return {"status": "not_connected_for_workspace", "rows": []}
    try:
        return fetch_gsc_summary()
    except Exception as exc:
        raise HTTPException(502, f"Search Console read failed: {str(exc)[:200]}")

@app.get("/api/approvals")
def approvals(member: WorkspaceMember = Depends(get_workspace_member), db: Session = Depends(get_db)):
    return [{"id": a.id, "run_id": a.run_id, "title": a.title, "rationale": a.rationale,
             "proposal": a.proposed_diff, "status": a.status}
            for a in db.query(Approval).filter_by(workspace_id=member.workspace_id).all()]

@app.post("/api/approvals/{approval_id}/decision")
def decide(approval_id: str, payload: ApprovalDecision, member: WorkspaceMember = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    a = db.query(Approval).filter_by(id=approval_id, workspace_id=member.workspace_id).first()
    if not a:
        raise HTTPException(404, "Approval not found")
    a.status = "approved_for_staging" if payload.decision == "approve_for_staging" else "rejected"
    if payload.decision == "approve_for_staging":
        a.approved_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": a.id, "status": a.status, "message": "Besluit geregistreerd; geen live websitewijziging uitgevoerd."}

# Website import endpoints require validated Supabase sessions and workspace roles.
import secrets
from pathlib import Path
from urllib.parse import urlparse
import dns.resolver
from app.models import WebsiteImport, WebsiteSnapshot
from app.services.snapshot import build_static_snapshot, _origin, _assert_public_dns
from app.services.storage import upload_snapshot_directory, download_snapshot_object, StorageConfigurationError, StorageError

@app.post("/api/websites/import-request")
def create_website_import(payload: dict, member: WorkspaceMember = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    raw_url = str(payload.get("url", "")).strip()
    try:
        origin = _origin(raw_url)
        _assert_public_dns(origin[1])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    normalized = f"https://{origin[1]}"
    token = secrets.token_urlsafe(24)
    item = WebsiteImport(
        id=str(uuid4()), workspace_id=member.workspace_id, submitted_url=raw_url,
        normalized_origin=normalized, verification_token=token,
        verification_method="dns_txt", status="pending_verification"
    )
    db.add(item); db.commit()
    return {"id": item.id, "status": item.status, "dns_record": f"_vv-site-verification.{origin[1]}",
            "dns_value": f"vv-site-verification={token}",
            "message": "Plaats deze TXT-record in DNS en start daarna de verificatie."}

@app.post("/api/websites/{website_id}/verify")
def verify_website_import(website_id: str, background: BackgroundTasks,
                          member: WorkspaceMember = Depends(require_roles("owner", "editor")), db: Session = Depends(get_db)):
    item = db.query(WebsiteImport).filter_by(id=website_id, workspace_id=member.workspace_id).first()
    if not item:
        raise HTTPException(404, "Website import niet gevonden.")
    if item.status == "verified":
        return {"id": item.id, "status": item.status, "message": "Domein is al geverifieerd."}
    host = urlparse(item.normalized_origin).hostname
    try:
        answers = dns.resolver.resolve(f"_vv-site-verification.{host}", "TXT", lifetime=5)
        expected = f"vv-site-verification={item.verification_token}"
        values = [b"".join(record.strings).decode("utf-8", "ignore") for record in answers]
        if expected not in values:
            raise HTTPException(403, "DNS-verificatie is nog niet gevonden.")
    except dns.resolver.NXDOMAIN:
        raise HTTPException(403, "DNS-verificatie is nog niet gevonden.")
    except dns.resolver.NoAnswer:
        raise HTTPException(403, "Er is nog geen TXT-record gepubliceerd.")
    except dns.exception.DNSException:
        raise HTTPException(502, "DNS-verificatie kon tijdelijk niet worden gecontroleerd.")
    item.status = "verified"; item.verified_at = datetime.now(timezone.utc); db.commit()
    snapshot_id = str(uuid4())
    previous = db.query(WebsiteSnapshot).filter_by(website_import_id=item.id).count()
    snapshot = WebsiteSnapshot(id=snapshot_id, workspace_id=member.workspace_id,
        website_import_id=item.id, version=previous + 1,
        storage_key=f"{member.workspace_id}/{item.id}/{snapshot_id}",
        status="queued", report={})
    db.add(snapshot); db.commit()
    background.add_task(build_snapshot_background, item.id, snapshot.id)
    return {"id": item.id, "status": "verified", "snapshot_id": snapshot.id, "snapshot_status": "queued"}

def build_snapshot_background(website_id: str, snapshot_id: str):
    db = SessionLocal()
    import asyncio
    import shutil
    import tempfile
    destination = None
    try:
        temp_root = Path(settings.snapshot_storage_dir).resolve()
        temp_root.mkdir(parents=True, exist_ok=True)
        destination = Path(tempfile.mkdtemp(prefix="snapshot-", dir=temp_root))
        item = db.query(WebsiteImport).filter_by(id=website_id).first()
        snapshot = db.query(WebsiteSnapshot).filter_by(id=snapshot_id).first()
        if not item or not snapshot:
            return
        snapshot.status = "building"; db.commit()
        preview_prefix = "/api/snapshots/" + snapshot.id
        report = asyncio.run(build_static_snapshot(item.submitted_url, str(destination),
            max_pages=settings.snapshot_max_pages, max_assets=settings.snapshot_max_assets,
            max_bytes=settings.snapshot_max_bytes, preview_prefix=preview_prefix))
        uploaded = upload_snapshot_directory(destination, snapshot.storage_key)
        report["storage"] = {"provider": "supabase_private", "objects_uploaded": uploaded}
        report["preview_url"] = preview_prefix + "/pages/index.html"
        snapshot.report = report
        snapshot.status = report.get("status", "completed")
        snapshot.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        snapshot = db.query(WebsiteSnapshot).filter_by(id=snapshot_id).first()
        if snapshot:
            snapshot.status = "failed"; snapshot.report = {"error": str(exc)[:300]}
            snapshot.completed_at = datetime.now(timezone.utc); db.commit()
    finally:
        if destination is not None:
            shutil.rmtree(destination, ignore_errors=True)
        db.close()

@app.get("/api/snapshots/{snapshot_id}/{file_path:path}")
def serve_snapshot_file(
    snapshot_id: str,
    file_path: str,
    member: WorkspaceMember = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    if not file_path or file_path.startswith("/") or chr(92) in file_path:
        raise HTTPException(404, "Snapshotbestand niet gevonden.")
    parts = file_path.split("/")
    if any(part in {"", ".", ".."} for part in parts) or len(parts) > 20:
        raise HTTPException(404, "Snapshotbestand niet gevonden.")
    try:
        snapshot_uuid = str(UUID(snapshot_id))
    except ValueError:
        raise HTTPException(404, "Snapshot niet gevonden.")
    snapshot = db.query(WebsiteSnapshot).filter_by(
        id=snapshot_uuid, workspace_id=member.workspace_id
    ).first()
    if not snapshot or snapshot.status not in {"captured", "partial"}:
        raise HTTPException(404, "Snapshot niet gevonden.")
    website = db.query(WebsiteImport).filter_by(
        id=snapshot.website_import_id, workspace_id=member.workspace_id
    ).first()
    if not website or website.status != "verified":
        raise HTTPException(404, "Snapshot niet gevonden.")
    expected_prefix = f"{member.workspace_id}/{website.id}/{snapshot.id}"
    if snapshot.storage_key != expected_prefix:
        raise HTTPException(404, "Snapshot niet gevonden.")
    try:
        body, content_type = download_snapshot_object(
            snapshot.storage_key, file_path, max_bytes=settings.snapshot_preview_max_file_bytes
        )
    except FileNotFoundError:
        raise HTTPException(404, "Snapshotbestand niet gevonden.")
    except StorageConfigurationError:
        raise HTTPException(503, "Private snapshot storage is niet geconfigureerd.")
    except (StorageError, ValueError):
        raise HTTPException(502, "Snapshotbestand kon niet veilig worden opgehaald.")
    allowed_types = {
        "text/html", "text/css", "text/plain", "application/json",
        "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
        "image/svg+xml", "image/x-icon", "font/woff", "font/woff2",
        "font/ttf", "font/otf", "application/font-woff", "application/octet-stream",
    }
    if content_type not in allowed_types:
        raise HTTPException(415, "Bestandstype niet toegestaan in preview.")
    headers = {
        "Content-Security-Policy": "default-src 'none'; script-src 'none'; connect-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; media-src 'self'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Cache-Control": "private, no-store, max-age=0",
        "Content-Disposition": "inline",
    }
    return Response(content=body, media_type=content_type, headers=headers)


@app.get("/api/websites/{website_id}")
def get_website_import(website_id: str, member: WorkspaceMember = Depends(get_workspace_member), db: Session = Depends(get_db)):
    item = db.query(WebsiteImport).filter_by(id=website_id, workspace_id=member.workspace_id).first()
    if not item: raise HTTPException(404, "Website import niet gevonden.")
    snapshots = db.query(WebsiteSnapshot).filter_by(website_import_id=item.id).order_by(WebsiteSnapshot.version.desc()).all()
    return {"id": item.id, "url": item.submitted_url, "status": item.status,
            "snapshots": [{"id": s.id, "version": s.version, "status": s.status, "preview_url": s.report.get("preview_url"), "report": s.report} for s in snapshots]}
