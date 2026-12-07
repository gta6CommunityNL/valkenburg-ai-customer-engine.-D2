from urllib.parse import urljoin, urlparse
from collections import deque
import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from app.config import settings

BLOCKED_PATHS = ("checkout","winkelwagen","cart","booking","reserve","reserveren","login","wp-admin","logout","account")
# Block analytics, advertising pixels and session replay. A staging copy can share production tracking IDs.
TRACKING_HOSTS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net",
    "googleadservices.com", "googlesyndication.com", "connect.facebook.net",
    "facebook.com/tr", "hotjar.com", "clarity.ms", "segment.io",
    "mixpanel.com", "amplitude.com", "fullstory.com"
)

def safe_url(url, host):
    p=urlparse(url)
    return p.scheme=="https" and p.hostname==host and not any(x in p.path.lower() for x in BLOCKED_PATHS)

def is_tracking_request(url):
    u=url.lower()
    return any(host in u for host in TRACKING_HOSTS)

async def crawl_read_only(start_url, max_pages=None):
    """Staging-only, sequential GET crawler. Tracking/ads/session replay requests are blocked."""
    host=settings.assert_staging_target(start_url)
    limit=min(max_pages or settings.crawl_max_pages,settings.crawl_max_pages)
    seen=set(); queue=deque([start_url]); pages=[]
    async with async_playwright() as p:
        browser=await p.chromium.launch(
            headless=True,
            proxy={"server": settings.snapshot_egress_proxy_url},
        )
        auth=None
        if settings.staging_basic_auth_user and settings.staging_basic_auth_password:
            auth={"username":settings.staging_basic_auth_user,"password":settings.staging_basic_auth_password}
        context=await browser.new_context(
            java_script_enabled=True,
            http_credentials=auth,
            user_agent="ValkenburgVerhalen-AuditBot/1.0 (+read-only staging quality audit)",
            extra_http_headers={"DNT":"1","X-Robots-Tag":"noindex"}
        )
        await context.route("**/*", lambda route: route.abort() if is_tracking_request(route.request.url) else route.continue_())
        page=await context.new_page()
        try:
            while queue and len(pages)<limit:
                url=queue.popleft()
                if url in seen or not safe_url(url,host): continue
                seen.add(url)
                try:
                    response=await page.goto(url,wait_until="domcontentloaded",timeout=settings.crawl_timeout_ms)
                    if not response or response.status>=400: continue
                    html=await page.content(); soup=BeautifulSoup(html,"html.parser")
                    title=soup.title.get_text(" ",strip=True) if soup.title else ""
                    meta=soup.find("meta",attrs={"name":"description"})
                    headings=[h.get_text(" ",strip=True) for h in soup.select("h1,h2")][:30]
                    excerpt=" ".join(soup.stripped_strings)[:10000]
                    links=[]
                    for a in soup.select("a[href]"):
                        dest=urljoin(url,a.get("href","")).split("#")[0]
                        if safe_url(dest,host) and dest not in seen:
                            links.append(dest); queue.append(dest)
                    pages.append({"url":url,"status":response.status,"title":title,"description":meta.get("content","") if meta else "",
                                  "headings":headings,"text_excerpt":excerpt,"links":list(dict.fromkeys(links))[:80]})
                except Exception as exc:
                    pages.append({"url":url,"error":str(exc)[:250]})
                # Conservative sequential pacing to avoid stressing the staging server.
                await asyncio.sleep(1.5)
        finally:
            await context.close(); await browser.close()
    return pages
