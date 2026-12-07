from uuid import uuid4
from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from app.db import get_db, SessionLocal
from app.models import Run, Approval, Persona, Finding
from app.config import settings
from app.schemas import RunCreate, ApprovalDecision
from app.services.runner import execute_run
from app.services.analytics import ga4_status, gsc_status, fetch_ga4_summary, fetch_gsc_summary

app = FastAPI(title="Valkenburg Verhalen AI Customer Simulation Engine", version="0.2.0")

@app.get("/health")
def health():
    return {"status": "ok", "environment": settings.app_env, "production_write_access": False}

@app.get("/api/status")
def status():
    return {"ga4": ga4_status(), "search_console": gsc_status(), "production_mode": "read_only",
            "scan_target": "staging_only", "staging_url_configured": bool(settings.staging_base_url)}

@app.get("/api/personas")
def personas(db: Session = Depends(get_db)):
    return [{"id": p.id, "name": p.name, "language": p.language, "profile": p.profile}
            for p in db.query(Persona).filter_by(workspace_id=settings.vv_workspace_id, active=True).all()]

@app.post("/api/runs")
def create_run(payload: RunCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        settings.assert_staging_target(str(payload.target_url))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    run = Run(id=str(uuid4()), workspace_id=settings.vv_workspace_id, target_url=str(payload.target_url),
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
def list_runs(db: Session = Depends(get_db)):
    return [{"id": r.id, "target_url": r.target_url, "status": r.status, "created_at": r.created_at, "summary": r.summary}
            for r in db.query(Run).filter_by(workspace_id=settings.vv_workspace_id).order_by(Run.created_at.desc()).limit(50).all()]

@app.get("/api/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)):
    r = db.query(Run).filter_by(id=run_id, workspace_id=settings.vv_workspace_id).first()
    if not r:
        raise HTTPException(404, "Run not found")
    findings = db.query(Finding).filter_by(run_id=r.id).all()
    return {"id": r.id, "status": r.status, "summary": r.summary,
            "findings": [{"title": f.title, "category": f.category, "severity": f.severity, "url": f.page_url,
                          "evidence": f.evidence, "recommendation": f.recommendation,
                          "confidence": float(f.confidence or 0)} for f in findings]}

@app.get("/api/analytics/ga4")
def ga4():
    try:
        return fetch_ga4_summary()
    except Exception as exc:
        raise HTTPException(502, f"GA4 read failed: {str(exc)[:200]}")

@app.get("/api/analytics/search-console")
def search_console():
    try:
        return fetch_gsc_summary()
    except Exception as exc:
        raise HTTPException(502, f"Search Console read failed: {str(exc)[:200]}")

@app.get("/api/approvals")
def approvals(db: Session = Depends(get_db)):
    return [{"id": a.id, "run_id": a.run_id, "title": a.title, "rationale": a.rationale,
             "proposal": a.proposed_diff, "status": a.status}
            for a in db.query(Approval).filter_by(workspace_id=settings.vv_workspace_id).all()]

@app.post("/api/approvals/{approval_id}/decision")
def decide(approval_id: str, payload: ApprovalDecision, db: Session = Depends(get_db)):
    a = db.query(Approval).filter_by(id=approval_id, workspace_id=settings.vv_workspace_id).first()
    if not a:
        raise HTTPException(404, "Approval not found")
    a.status = "approved_for_staging" if payload.decision == "approve_for_staging" else "rejected"
    if payload.decision == "approve_for_staging":
        a.approved_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": a.id, "status": a.status, "message": "Besluit geregistreerd; geen live websitewijziging uitgevoerd."}
