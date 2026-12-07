from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException

from app import auth


USER_ID = "2556769d-7ec3-4214-b6b7-4e82d02e8533"
WORKSPACE_ID = "64117c4e-95e6-4568-99c4-1473f6dc1261"


class FakeResult:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row


class FakeDB:
    def __init__(self, role="owner"):
        self.role = role
        self.statement = None
        self.params = None

    def execute(self, statement, params):
        self.statement = str(statement)
        self.params = params
        return FakeResult((self.role,) if self.role else None)


def configure(monkeypatch, role="owner"):
    monkeypatch.setattr(auth.settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(auth.settings, "supabase_publishable_key", "sb_publishable_test")
    monkeypatch.setattr(auth.settings, "supabase_auth_timeout_seconds", 5.0)
    monkeypatch.setattr(auth.settings, "vv_workspace_id", WORKSPACE_ID)
    monkeypatch.setattr(
        auth.httpx,
        "get",
        lambda *args, **kwargs: httpx.Response(200, json={"id": USER_ID}, request=httpx.Request("GET", args[0])),
    )
    return FakeDB(role)


def test_valid_supabase_user_requires_workspace_membership(monkeypatch):
    db = configure(monkeypatch)
    member = auth.get_workspace_member("Bearer valid-token", None, db)
    assert member.user_id == USER_ID
    assert member.workspace_id == WORKSPACE_ID
    assert member.role == "owner"
    assert db.params == {"user_id": USER_ID, "workspace_id": WORKSPACE_ID}
    assert "public.workspace_members" in db.statement


def test_workspace_header_is_checked_against_membership(monkeypatch):
    db = configure(monkeypatch)
    other_workspace = "5c46ad1a-8fd1-4ad5-a36f-6db4fdfbaf6c"
    auth.get_workspace_member("Bearer valid-token", other_workspace, db)
    assert db.params["workspace_id"] == other_workspace


def test_missing_bearer_token_is_rejected(monkeypatch):
    db = configure(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        auth.get_workspace_member(None, None, db)
    assert exc.value.status_code == 401


def test_invalid_supabase_token_is_rejected(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(
        auth.httpx,
        "get",
        lambda *args, **kwargs: httpx.Response(401, request=httpx.Request("GET", args[0])),
    )
    with pytest.raises(HTTPException) as exc:
        auth.get_workspace_member("Bearer expired", None, FakeDB())
    assert exc.value.status_code == 401


def test_non_member_is_forbidden(monkeypatch):
    db = configure(monkeypatch, role=None)
    with pytest.raises(HTTPException) as exc:
        auth.get_workspace_member("Bearer valid-token", None, db)
    assert exc.value.status_code == 403


def test_reviewer_cannot_use_editor_only_action(monkeypatch):
    member = auth.WorkspaceMember(USER_ID, WORKSPACE_ID, "reviewer")
    dependency = auth.require_roles("owner", "editor")
    with pytest.raises(HTTPException) as exc:
        dependency(member)
    assert exc.value.status_code == 403
