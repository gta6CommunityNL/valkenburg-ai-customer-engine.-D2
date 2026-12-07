"""Snapshot storage abstraction.

Local filesystem is for development only. Production requires durable private
object storage with tenant-scoped permissions and signed, short-lived preview access.
"""
from pathlib import Path
from app.config import settings

def snapshot_path(storage_key: str) -> Path:
    root = Path(settings.snapshot_storage_dir).resolve()
    target = (root / storage_key).resolve()
    if root not in target.parents:
        raise ValueError("Invalid snapshot storage key")
    return target

def preview_url(storage_key: str) -> str:
    base = settings.snapshot_preview_base_url.rstrip("/")
    return f"{base}/s/{storage_key}/pages/index.html"
