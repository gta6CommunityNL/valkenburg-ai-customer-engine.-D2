from dataclasses import dataclass
from uuid import UUID

import httpx
from fastapi import Depends, Header, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db


@dataclass(frozen=True)
class WorkspaceMember:
    user_id: str
    workspace_id: str
    role: str


def get_workspace_member(
    authorization: str | None = Header(default=None),
    x_workspace_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> WorkspaceMember:
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise HTTPException(503, "Authentication is not configured.")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "A valid Supabase access token is required.")
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise HTTPException(401, "Invalid access token.")
    try:
        response = httpx.get(
            settings.supabase_url.rstrip("/") + "/auth/v1/user",
            headers={"apikey": settings.supabase_publishable_key, "Authorization": "Bearer " + token},
            timeout=settings.supabase_auth_timeout_seconds,
            follow_redirects=False,
            proxy=settings.snapshot_egress_proxy_url,
            trust_env=False,
        )
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service is temporarily unavailable.")
    if response.status_code in (401, 403):
        raise HTTPException(401, "Invalid or expired access token.")
    if response.status_code != 200:
        raise HTTPException(503, "Could not validate access token.")
    try:
        user_id = str(UUID(response.json()["id"]))
        workspace_id = str(UUID(x_workspace_id or settings.vv_workspace_id))
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Invalid user or workspace identity.")
    membership = db.execute(
        text("select member_role from public.workspace_members where user_id=:user_id and workspace_id=:workspace_id limit 1"),
        {"user_id": user_id, "workspace_id": workspace_id},
    ).first()
    if not membership:
        raise HTTPException(403, "You are not a member of this workspace.")
    role = str(membership[0])
    if role not in {"owner", "editor", "reviewer"}:
        raise HTTPException(403, "Workspace role is not permitted.")
    return WorkspaceMember(user_id, workspace_id, role)


def require_roles(*roles: str):
    def dependency(member: WorkspaceMember = Depends(get_workspace_member)) -> WorkspaceMember:
        if member.role not in roles:
            raise HTTPException(403, "Your workspace role cannot perform this action.")
        return member
    return dependency
