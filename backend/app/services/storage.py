"""Private Supabase Storage adapter for static website snapshots.

Only the trusted backend uses the service-role key. Browser access is proxied
through authenticated API routes; no public or signed object URLs are emitted.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path
from urllib.parse import quote

import httpx

from app.config import settings


class StorageConfigurationError(RuntimeError):
    pass


class StorageError(RuntimeError):
    pass


def _storage_headers() -> dict[str, str]:
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise StorageConfigurationError("Private snapshot storage is not configured.")
    key = settings.supabase_service_role_key
    return {"apikey": key, "Authorization": "Bearer " + key}


def _object_url(key: str) -> str:
    if not key or key.startswith("/") or "\\" in key:
        raise ValueError("Invalid object key.")
    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid object key.")
    encoded = "/".join(quote(part, safe="") for part in parts)
    return settings.supabase_url.rstrip("/") + "/storage/v1/object/" + quote(settings.snapshot_storage_bucket, safe="") + "/" + encoded


def upload_snapshot_directory(directory: str | Path, storage_key: str) -> int:
    root = Path(directory).resolve()
    if not root.is_dir():
        raise StorageError("Snapshot output directory does not exist.")
    headers = _storage_headers()
    uploaded = 0
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, proxy=settings.snapshot_egress_proxy_url, trust_env=False) as client:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if any(part in {"", ".", ".."} for part in relative.parts):
                raise StorageError("Invalid snapshot file path.")
            key = storage_key.rstrip("/") + "/" + relative.as_posix()
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            request_headers = {
                **headers,
                "Content-Type": content_type,
                "x-upsert": "false",
            }
            try:
                response = client.post(_object_url(key), headers=request_headers, content=path.read_bytes())
                response.raise_for_status()
            except (httpx.HTTPError, OSError) as exc:
                raise StorageError("Snapshot upload to private storage failed.") from exc
            uploaded += 1
    if uploaded == 0:
        raise StorageError("Snapshot contains no files.")
    return uploaded


def download_snapshot_object(storage_key: str, relative_path: str, *, max_bytes: int) -> tuple[bytes, str]:
    if not relative_path or relative_path.startswith("/") or "\\" in relative_path:
        raise ValueError("Invalid snapshot file path.")
    parts = relative_path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid snapshot file path.")
    if len(parts) > 20:
        raise ValueError("Snapshot file path is too deep.")
    key = storage_key.rstrip("/") + "/" + relative_path
    headers = _storage_headers()
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=False, proxy=settings.snapshot_egress_proxy_url, trust_env=False) as client:
            with client.stream("GET", _object_url(key), headers=headers) as response:
                if response.status_code == 404:
                    raise FileNotFoundError("Snapshot object not found.")
                response.raise_for_status()
                declared = int(response.headers.get("content-length", "0") or "0")
                if declared > max_bytes:
                    raise StorageError("Snapshot object exceeds preview size limit.")
                chunks = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise StorageError("Snapshot object exceeds preview size limit.")
                    chunks.append(chunk)
                body = b"".join(chunks)
                content_type = response.headers.get("content-type", mimetypes.guess_type(parts[-1])[0] or "application/octet-stream")
                return body, content_type.split(";", 1)[0].strip().lower()
    except FileNotFoundError:
        raise
    except (httpx.HTTPError, OSError) as exc:
        raise StorageError("Private snapshot download failed.") from exc
