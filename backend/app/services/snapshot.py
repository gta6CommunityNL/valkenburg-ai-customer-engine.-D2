"""Bounded same-origin static snapshot builder.

This is an import primitive, not a production-ready public endpoint. Call it only
after domain-control verification and from a worker with restricted egress.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

import httpx
from bs4 import BeautifulSoup
from app.config import settings

TRACKING_HOSTS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net",
    "googleadservices.com", "googlesyndication.com", "connect.facebook.net",
    "facebook.com", "hotjar.com", "clarity.ms", "segment.io", "mixpanel.com",
    "amplitude.com", "fullstory.com",
)
SKIP_PATH_PARTS = (
    "/wp-admin", "/wp-login", "/login", "/logout", "/account", "/checkout",
    "/cart", "/basket", "/booking", "/reserve", "/reserveren", "/wp-json",
)

class SnapshotError(ValueError):
    pass

def _origin(url: str) -> tuple[str, str, int]:
    p = urlparse(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise SnapshotError("Alleen HTTPS-URL's zonder inloggegevens zijn toegestaan.")
    if p.port not in (None, 443):
        raise SnapshotError("Alleen standaard HTTPS-poort 443 is toegestaan.")
    host = p.hostname.lower().rstrip(".")
    if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal")):
        raise SnapshotError("Lokale of interne hostnamen zijn niet toegestaan.")
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host) or ":" in host:
        raise SnapshotError("IP-adressen zijn niet toegestaan; gebruik een geverifieerde domeinnaam.")
    return ("https", host, 443)

def _assert_public_dns(host: str) -> None:
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SnapshotError("Domein kan niet via DNS worden gevonden.") from exc
    ips = {item[4][0] for item in answers}
    if not ips:
        raise SnapshotError("Domein heeft geen bruikbaar IP-adres.")
    for raw in ips:
        ip = ipaddress.ip_address(raw)
        if not ip.is_global:
            raise SnapshotError("Domein verwijst naar een niet-publiek IP-adres; import geweigerd.")

def _is_tracking(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == item or host.endswith("." + item) for item in TRACKING_HOSTS)

def _safe_path(path: str) -> bool:
    low = path.lower()
    return not any(part in low for part in SKIP_PATH_PARTS)

def _local_name(url: str, default_ext: str = ".html") -> str:
    p = urlparse(url)
    path = p.path or "/"
    if path.endswith("/"):
        path += "index.html"
    elif not Path(path).suffix:
        path += default_ext
    cleaned = re.sub(r"[^a-zA-Z0-9._/-]", "_", path).lstrip("/")
    if not cleaned or cleaned.startswith("../") or "/../" in cleaned:
        raise SnapshotError("Ongeldig bestandspad.")
    if p.query:
        import hashlib
        stem, suffix = str(Path(cleaned).with_suffix("")), Path(cleaned).suffix
        cleaned = f"{stem}-{hashlib.sha256(p.query.encode()).hexdigest()[:10]}{suffix}"
    return cleaned

def _same_origin(url: str, origin: tuple[str, str, int]) -> bool:
    try:
        return _origin(url) == origin and _safe_path(urlparse(url).path)
    except SnapshotError:
        return False

async def build_static_snapshot(start_url: str, destination: str, *,
                                max_pages: int = 100, max_assets: int = 500,
                                max_bytes: int = 50_000_000, delay_seconds: float = 1.5, preview_prefix: str = "") -> dict:
    """Download a limited same-origin static snapshot; never submits forms or follows cross-origin links."""
    origin = _origin(start_url)
    _assert_public_dns(origin[1])
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=True)
    queue = [start_url]
    seen_pages: set[str] = set()
    seen_assets: set[str] = set()
    errors: list[dict] = []
    page_records: list[dict] = []
    total_bytes = 0

    timeout = httpx.Timeout(20.0, connect=10.0)
    headers = {
        "User-Agent": "WebsiteSnapshotBot/1.0 (+authorized website quality snapshot)",
        "DNT": "1",
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.5",
    }
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    async with httpx.AsyncClient(timeout=timeout, limits=limits, headers=headers,
                                 follow_redirects=False, verify=True,
                                 proxy=settings.snapshot_egress_proxy_url, trust_env=False) as client:
        async def fetch(url: str, asset: bool = False, redirects: int = 0):
            nonlocal total_bytes
            if not _same_origin(url, origin) or _is_tracking(url):
                return None
            _assert_public_dns(origin[1])
            try:
                async with client.stream("GET", url) as streamed:
                    if streamed.status_code in (301, 302, 303, 307, 308):
                        location = streamed.headers.get("location")
                        if redirects >= 5:
                            errors.append({"url": url, "reason": "maximaal aantal redirects bereikt"})
                            return None
                        if location and _same_origin(urljoin(url, location), origin):
                            return await fetch(urljoin(url, location), asset, redirects + 1)
                        errors.append({"url": url, "reason": "redirect buiten toegestane origin of redirect geweigerd"})
                        return None
                    if streamed.status_code >= 400:
                        errors.append({"url": url, "reason": f"HTTP {streamed.status_code}"})
                        return None
                    declared_size = int(streamed.headers.get("content-length", "0") or "0")
                    if declared_size > 5_000_000 or total_bytes + declared_size > max_bytes:
                        errors.append({"url": url, "reason": "byte-limiet bereikt"})
                        return None
                    chunks = []
                    received = 0
                    async for chunk in streamed.aiter_bytes():
                        received += len(chunk)
                        if received > 5_000_000 or total_bytes + received > max_bytes:
                            errors.append({"url": url, "reason": "byte-limiet bereikt tijdens stream"})
                            return None
                        chunks.append(chunk)
                    body = b"".join(chunks)
                    response = httpx.Response(
                        status_code=streamed.status_code,
                        headers=streamed.headers,
                        content=body,
                        request=streamed.request,
                    )
                total_bytes += len(body)
                await asyncio.sleep(max(1.0, delay_seconds))
                return response
            except Exception as exc:
                errors.append({"url": url, "reason": str(exc)[:180]})
                return None

        while queue and len(seen_pages) < max_pages and total_bytes < max_bytes:
            url = urldefrag(queue.pop(0))[0]
            if url in seen_pages or not _same_origin(url, origin):
                continue
            seen_pages.add(url)
            response = await fetch(url)
            if response is None:
                continue
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                errors.append({"url": url, "reason": "URL leverde geen HTML-pagina"})
                continue
            soup = BeautifulSoup(response.text, "html.parser")
            # Keep snapshots static: remove executable scripts, frames and refresh redirects.
            for node in soup.find_all(["script", "iframe", "noscript"]):
                node.decompose()
            for node in soup.find_all("meta"):
                if (node.get("http-equiv") or "").lower() == "refresh":
                    node.decompose()
            # Remove known tracking and telemetry nodes before saving the static copy.
            for node in soup.find_all(["img"]):
                src = node.get("src") or node.get("data-src") or ""
                if src and _is_tracking(urljoin(url, src)):
                    node.decompose()
            for form in soup.find_all("form"):
                form.attrs.pop("action", None)
                form.attrs["data-snapshot-disabled"] = "true"
            for node in soup.select("button, input, select, textarea"):
                node.attrs["disabled"] = "disabled"
            for a in soup.select("a[href]"):
                target = urldefrag(urljoin(url, a.get("href", "")))[0]
                if _same_origin(target, origin):
                    queue.append(target)
                    a["href"] = preview_prefix.rstrip("/") + "/" + str(Path("pages") / _local_name(target))
                else:
                    a["data-external-link-blocked"] = "true"
                    a["title"] = "Externe link uitgeschakeld in de offline testkopie"
                    a["href"] = "#external-link-disabled"
            for tag in soup.find_all(True):
                if tag.name == "a":
                    continue
                for attr in ("src", "href", "poster"):
                    raw = tag.get(attr)
                    if not raw:
                        continue
                    absolute = urljoin(url, raw)
                    if _same_origin(absolute, origin) and absolute not in seen_assets and len(seen_assets) < max_assets:
                        asset_response = await fetch(absolute, asset=True)
                        if asset_response is not None and "text/html" not in asset_response.headers.get("content-type", "").lower():
                            asset_path = _local_name(absolute, ".bin")
                            out = root / "assets" / asset_path
                            out.parent.mkdir(parents=True, exist_ok=True)
                            out.write_bytes(asset_response.content)
                            seen_assets.add(absolute)
                            tag[attr] = preview_prefix.rstrip("/") + "/" + str(Path("assets") / asset_path)
                    elif _is_tracking(absolute):
                        tag.attrs.pop(attr, None)
                    elif urlparse(absolute).scheme in ("http", "https") and urlparse(absolute).hostname != origin[1]:
                        if tag.name in ("img", "script", "iframe", "source", "link"):
                            tag.attrs.pop(attr, None)
            rel_path = _local_name(url)
            out = root / "pages" / rel_path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(str(soup), encoding="utf-8")
            page_records.append({"source_url": url, "snapshot_path": str(Path("pages") / rel_path),
                                 "status": response.status_code, "title": soup.title.get_text(" ", strip=True) if soup.title else ""})

    report = {
        "source_url": start_url, "origin": f"https://{origin[1]}", "status": "partial" if errors else "captured",
        "pages_captured": len(page_records), "assets_captured": len(seen_assets),
        "bytes_downloaded": total_bytes, "pages": page_records, "errors": errors,
        "limitations": ["Dynamische serverfuncties, login, formulieren, betalingen en externe API's zijn niet gekopieerd.",
                        "Snapshot is statisch en moet op een aparte origin zonder productiecookies of outbound netwerk worden geserveerd."],
    }
    (root / "snapshot-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
