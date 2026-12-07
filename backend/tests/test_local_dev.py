import pytest

from app import local_dev


def test_local_identity_requires_explicit_supabase_user(monkeypatch):
    monkeypatch.setattr(local_dev.settings, "local_dev_user_id", None)
    with pytest.raises(RuntimeError, match="LOCAL_DEV_USER_ID is required"):
        local_dev._local_identity()


def test_local_identity_accepts_only_uuid_values(monkeypatch):
    monkeypatch.setattr(local_dev.settings, "local_dev_user_id", "not-a-uuid")
    with pytest.raises(RuntimeError, match="valid UUIDs"):
        local_dev._local_identity()


def test_local_identity_returns_configured_user_and_workspace(monkeypatch):
    user_id = "2556769d-7ec3-4214-b6b7-4e82d02e8533"
    workspace_id = "64117c4e-95e6-4568-99c4-1473f6dc1261"
    monkeypatch.setattr(local_dev.settings, "local_dev_user_id", user_id)
    monkeypatch.setattr(local_dev.settings, "vv_workspace_id", workspace_id)
    assert local_dev._local_identity() == (user_id, workspace_id)
