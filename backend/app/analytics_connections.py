from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, quote
from uuid import uuid4

import httpx
import requests
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import WorkspaceMember, get_authenticated_user_id, require_roles, get_workspace_member
from app.config import settings
from app.db import get_db
from app.models import AnalyticsConnection, AnalyticsOAuthState


router = APIRouter()
GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters.readonly",
)
CLARITY_EXPORT_URL = "https://www.clarity.ms/export-data/api/v1/project-live-insights"


class GoogleProperties(BaseModel):
    ga4_property_id: str | None = Field(default=None, max_length=40)
    gsc_site_url: str | None = Field(default=None, max_length=300)


class ClarityConnection(BaseModel):
    project_id: str = Field(min_length=1, max_length=200)
    api_token: str = Field(min_length=20, max_length=4096)


def _fernet() -> Fernet:
    key = settings.analytics_encryption_key
    if not key:
        raise HTTPException(503, "Analytics credential encryption is not configured.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        raise HTTPException(503, "Analytics credential encryption is not configured correctly.")


def _seal(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def _open(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError):
        raise HTTPException(503, "Stored analytics credentials could not be opened.")


def _require_google_oauth_config() -> tuple[str, str, str]:
    client_id = settings.google_oauth_client_id
    client_secret = settings.google_oauth_client_secret
    redirect_uri = settings.google_oauth_redirect_uri
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(503, "Google OAuth is not configured on the server.")
    _fernet()
    return client_id, client_secret, redirect_uri


def _google_connection(db: Session, workspace_id: str) -> AnalyticsConnection:
    connection = db.query(AnalyticsConnection).filter_by(
        workspace_id=workspace_id, provider="google", connection_status="connected"
    ).first()
    if not connection:
        raise HTTPException(409, "Google is not connected for this workspace.")
    return connection


def _google_credentials(connection: AnalyticsConnection) -> Credentials:
    client_id, client_secret, _ = _require_google_oauth_config()
    refresh_token = _open(connection.credential_ciphertext)
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=connection.granted_scopes or list(GOOGLE_SCOPES),
    )
    try:
        session = requests.Session()
        session.trust_env = False
        if settings.snapshot_egress_proxy_url:
            session.proxies = {
                "http": settings.snapshot_egress_proxy_url,
                "https": settings.snapshot_egress_proxy_url,
            }
        creds.refresh(GoogleAuthRequest(session=session))
    except Exception:
        raise HTTPException(502, "Google authorization expired or could not be refreshed. Reconnect Google for this workspace.")
    return creds


def connection_statuses(member: WorkspaceMember, db: Session) -> dict:
    rows = db.query(AnalyticsConnection).filter_by(workspace_id=member.workspace_id).all()
    google = next((row for row in rows if row.provider == "google"), None)
    clarity = next((row for row in rows if row.provider == "clarity"), None)
    google_active = google is not None and google.connection_status == "connected"
    clarity_active = clarity is not None and clarity.connection_status == "connected"
    return {
        "ga4": {
            "source": "GA4",
            "status": "connected" if google_active and google.ga4_property_id else "not_connected",
            "mode": "aggregate_read_only",
            "property_id": google.ga4_property_id if google_active else None,
        },
        "search_console": {
            "source": "Search Console",
            "status": "connected" if google_active and google.gsc_site_url else "not_connected",
            "mode": "read_only",
            "site": google.gsc_site_url if google_active else None,
        },
        "clarity": {
            "source": "Microsoft Clarity",
            "status": "connected" if clarity_active else "not_connected",
            "mode": "aggregate_read_only",
            "project_id": clarity.external_property_id if clarity_active else None,
        },
    }


@router.get("/api/workspaces")
def list_workspaces(
    user_id: str = Depends(get_authenticated_user_id),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text("select workspace_id, member_role from public.workspace_members where user_id=:user_id order by created_at, workspace_id"),
        {"user_id": user_id},
    ).all()
    return [{"id": str(row[0]), "role": str(row[1])} for row in rows]


@router.get("/api/analytics/connections")
def list_connections(
    member: WorkspaceMember = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    return connection_statuses(member, db)


@router.post("/api/analytics/google/start")
def start_google_connection(
    member: WorkspaceMember = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    client_id, _, redirect_uri = _require_google_oauth_config()
    now = datetime.now(timezone.utc)
    db.query(AnalyticsOAuthState).filter(AnalyticsOAuthState.expires_at <= now).delete(synchronize_session=False)
    raw_state = secrets.token_urlsafe(32)
    state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
    db.add(AnalyticsOAuthState(
        state_hash=state_hash,
        workspace_id=member.workspace_id,
        user_id=member.user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    ))
    db.commit()
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": raw_state,
    }
    return {"authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)}


@router.get("/api/analytics/google/callback")
def google_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    dashboard = settings.dashboard_public_url.rstrip("/")
    if error or not code or len(code) > 8192 or not state or len(state) > 256:
        return RedirectResponse(dashboard + "?analytics=google-error", status_code=303)
    client_id, client_secret, redirect_uri = _require_google_oauth_config()
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    oauth_state = db.query(AnalyticsOAuthState).filter(
        AnalyticsOAuthState.state_hash == state_hash,
        AnalyticsOAuthState.expires_at > datetime.now(timezone.utc),
    ).first()
    if not oauth_state:
        return RedirectResponse(dashboard + "?analytics=google-state-error", status_code=303)
    membership = db.execute(
        text("select member_role from public.workspace_members where user_id=:user_id and workspace_id=:workspace_id limit 1"),
        {"user_id": oauth_state.user_id, "workspace_id": oauth_state.workspace_id},
    ).first()
    db.delete(oauth_state)
    db.commit()
    if not membership or str(membership[0]) != "owner":
        return RedirectResponse(dashboard + "?analytics=google-owner-required", status_code=303)
    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=15,
            proxy=settings.snapshot_egress_proxy_url or None,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError:
        return RedirectResponse(dashboard + "?analytics=google-exchange-error", status_code=303)
    if response.status_code != 200:
        return RedirectResponse(dashboard + "?analytics=google-exchange-error", status_code=303)
    try:
        token_data = response.json()
        granted = set(str(token_data.get("scope", "")).split())
        refresh_token = token_data.get("refresh_token")
    except (ValueError, TypeError):
        return RedirectResponse(dashboard + "?analytics=google-exchange-error", status_code=303)
    connection = db.query(AnalyticsConnection).filter_by(
        workspace_id=oauth_state.workspace_id, provider="google"
    ).first()
    if not granted and connection:
        granted = set(connection.granted_scopes or [])
    if not set(GOOGLE_SCOPES).issubset(granted) or (not refresh_token and not connection):
        return RedirectResponse(dashboard + "?analytics=google-scope-error", status_code=303)
    stored_refresh_token = refresh_token or _open(connection.credential_ciphertext)
    if connection:
        connection.credential_ciphertext = _seal(stored_refresh_token)
        connection.granted_scopes = sorted(granted)
        connection.connection_status = "connected"
        connection.connected_by = oauth_state.user_id
        connection.updated_at = datetime.now(timezone.utc)
    else:
        connection = AnalyticsConnection(
            id=str(uuid4()),
            workspace_id=oauth_state.workspace_id,
            provider="google",
            credential_ciphertext=_seal(stored_refresh_token),
            granted_scopes=sorted(granted),
            connection_status="connected",
            connected_by=oauth_state.user_id,
        )
        db.add(connection)
    db.commit()
    return RedirectResponse(dashboard + "?analytics=google-connected&workspace=" + quote(oauth_state.workspace_id, safe=""), status_code=303)


@router.put("/api/analytics/google/properties")
def configure_google_properties(
    payload: GoogleProperties,
    member: WorkspaceMember = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    connection = _google_connection(db, member.workspace_id)
    ga4_id = payload.ga4_property_id.strip() if payload.ga4_property_id else None
    gsc_site = payload.gsc_site_url.strip() if payload.gsc_site_url else None
    if ga4_id and not ga4_id.isdigit():
        raise HTTPException(400, "GA4 Property ID must contain digits only.")
    if gsc_site and not (gsc_site.startswith("https://") or gsc_site.startswith("http://") or gsc_site.startswith("sc-domain:")):
        raise HTTPException(400, "Search Console property must be an https URL or sc-domain property.")
    if not ga4_id and not gsc_site:
        raise HTTPException(400, "Enter a GA4 Property ID, a Search Console property, or both.")
    connection.ga4_property_id = ga4_id
    connection.gsc_site_url = gsc_site
    connection.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "saved", "ga4_property_id": ga4_id, "gsc_site_url": gsc_site}


@router.post("/api/analytics/clarity")
def connect_clarity(
    payload: ClarityConnection,
    member: WorkspaceMember = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    _fernet()
    project_id = payload.project_id.strip()
    api_token = payload.api_token.strip()
    if not project_id or not api_token:
        raise HTTPException(400, "A Clarity project ID and API token are required.")
    try:
        response = httpx.get(
            CLARITY_EXPORT_URL,
            params={"numOfDays": 1},
            headers={"Authorization": "Bearer " + api_token},
            timeout=20,
            proxy=settings.snapshot_egress_proxy_url or None,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError:
        raise HTTPException(502, "Clarity could not be reached. The token was not stored.")
    if response.status_code == 401:
        raise HTTPException(401, "Clarity rejected this project token. The token was not stored.")
    if response.status_code == 403:
        raise HTTPException(403, "Clarity denied access to this project. The token was not stored.")
    if response.status_code == 429:
        raise HTTPException(429, "Clarity's daily export limit was reached. The token was not stored.")
    if response.status_code != 200:
        raise HTTPException(502, "Clarity connection check failed. The token was not stored.")
    try:
        response.json()
    except ValueError:
        raise HTTPException(502, "Clarity returned an invalid response. The token was not stored.")
    connection = db.query(AnalyticsConnection).filter_by(
        workspace_id=member.workspace_id, provider="clarity"
    ).first()
    if connection:
        connection.external_property_id = project_id
        connection.credential_ciphertext = _seal(api_token)
        connection.connection_status = "connected"
        connection.connected_by = member.user_id
        connection.updated_at = datetime.now(timezone.utc)
    else:
        connection = AnalyticsConnection(
            id=str(uuid4()),
            workspace_id=member.workspace_id,
            provider="clarity",
            external_property_id=project_id,
            credential_ciphertext=_seal(api_token),
            connection_status="connected",
            connected_by=member.user_id,
        )
        db.add(connection)
    db.commit()
    return {"status": "connected", "project_id": project_id}


@router.delete("/api/analytics/connections/{provider}")
def disconnect_provider(
    provider: str,
    member: WorkspaceMember = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    if provider not in {"google", "clarity"}:
        raise HTTPException(404, "Analytics provider not found.")
    db.query(AnalyticsConnection).filter_by(
        workspace_id=member.workspace_id, provider=provider
    ).delete()
    db.commit()
    return {"status": "disconnected"}


@router.get("/api/analytics/ga4")
def ga4(
    member: WorkspaceMember = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    connection = _google_connection(db, member.workspace_id)
    if not connection.ga4_property_id:
        return {"status": "not_configured", "rows": []}
    creds = _google_credentials(connection)
    endpoint = "https://analyticsdata.googleapis.com/v1beta/properties/" + connection.ga4_property_id + ":runReport"
    body = {
        "dateRanges": [{"startDate": "28daysAgo", "endDate": "yesterday"}],
        "dimensions": [{"name": "pagePath"}],
        "metrics": [{"name": "sessions"}, {"name": "engagedSessions"}, {"name": "keyEvents"}],
        "limit": "250",
    }
    try:
        response = httpx.post(
            endpoint,
            json=body,
            headers={"Authorization": "Bearer " + creds.token},
            timeout=20,
            proxy=settings.snapshot_egress_proxy_url or None,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError:
        raise HTTPException(502, "GA4 read failed for this workspace.")
    if response.status_code in (401, 403):
        raise HTTPException(403, "Google denied GA4 access to this workspace property.")
    if response.status_code != 200:
        raise HTTPException(502, "GA4 read failed for this workspace.")
    try:
        result = response.json()
        rows = [
            {
                "page_path": (row.get("dimensionValues") or [{}])[0].get("value", ""),
                "sessions": (row.get("metricValues") or [{}, {}, {}])[0].get("value", "0"),
                "engaged_sessions": (row.get("metricValues") or [{}, {}, {}])[1].get("value", "0"),
                "key_events": (row.get("metricValues") or [{}, {}, {}])[2].get("value", "0"),
            }
            for row in result.get("rows", [])
        ]
    except (ValueError, TypeError, IndexError):
        raise HTTPException(502, "GA4 returned an invalid response.")
    return {"status": "ok", "workspace_id": member.workspace_id,
            "property_id": connection.ga4_property_id, "rows": rows}


@router.get("/api/analytics/search-console")
def search_console(
    member: WorkspaceMember = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    connection = _google_connection(db, member.workspace_id)
    if not connection.gsc_site_url:
        return {"status": "not_configured", "rows": []}
    creds = _google_credentials(connection)
    from datetime import date
    from datetime import timedelta
    end_date = (date.today() - timedelta(days=1)).isoformat()
    start_date = (date.today() - timedelta(days=28)).isoformat()
    endpoint = "https://searchconsole.googleapis.com/webmasters/v3/sites/" + quote(connection.gsc_site_url, safe="") + "/searchAnalytics/query"
    try:
        response = httpx.post(
            endpoint,
            json={"startDate": start_date, "endDate": end_date, "dimensions": ["page"], "rowLimit": 250},
            headers={"Authorization": "Bearer " + creds.token},
            timeout=20,
            proxy=settings.snapshot_egress_proxy_url or None,
            follow_redirects=False,
            trust_env=False,
        )
    except httpx.HTTPError:
        raise HTTPException(502, "Search Console read failed for this workspace.")
    if response.status_code in (401, 403):
        raise HTTPException(403, "Google denied Search Console access to this workspace property.")
    if response.status_code != 200:
        raise HTTPException(502, "Search Console read failed for this workspace.")
    try:
        result = response.json()
        rows = result.get("rows", [])
    except (ValueError, TypeError):
        raise HTTPException(502, "Search Console returned an invalid response.")
    return {"status": "ok", "workspace_id": member.workspace_id,
            "site": connection.gsc_site_url, "rows": rows}


@router.get("/api/analytics/clarity")
def clarity(
    member: WorkspaceMember = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    connection = db.query(AnalyticsConnection).filter_by(
        workspace_id=member.workspace_id, provider="clarity", connection_status="connected"
    ).with_for_update().first()
    if not connection:
        return {"status": "not_configured", "rows": []}
    now = datetime.now(timezone.utc)
    last_export_at = connection.last_export_at
    if last_export_at is not None:
        if last_export_at.tzinfo is None:
            last_export_at = last_export_at.replace(tzinfo=timezone.utc)
        if now - last_export_at < timedelta(hours=3):
            raise HTTPException(429, "Clarity exports are limited to one request every three hours for this workspace.")
    connection.last_export_at = now
    db.commit()
    token = _open(connection.credential_ciphertext)
    try:
        response = httpx.get(
            CLARITY_EXPORT_URL,
            params={"numOfDays": 1},
            headers={"Authorization": "Bearer " + token},
            timeout=20,
            follow_redirects=False,
            proxy=settings.snapshot_egress_proxy_url or None,
            trust_env=False,
        )
    except httpx.HTTPError:
        raise HTTPException(502, "Clarity read failed for this workspace.")
    if response.status_code == 401:
        raise HTTPException(401, "Clarity token expired or was revoked.")
    if response.status_code == 429:
        raise HTTPException(429, "Clarity's daily export limit was reached.")
    if response.status_code != 200:
        raise HTTPException(502, "Clarity read failed for this workspace.")
    try:
        return {"status": "ok", "workspace_id": member.workspace_id, "project_id": connection.external_property_id, "data": response.json()}
    except ValueError:
        raise HTTPException(502, "Clarity returned an invalid response.")
