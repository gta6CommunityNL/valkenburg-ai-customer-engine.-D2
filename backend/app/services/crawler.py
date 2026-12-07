from urllib.parse import urljoin, urlparse
from collections import deque
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from app.config import settings

BLOCKED = ("checkout","winkelwagen","cart","booking","reserve","reserveren","login","wp-admin","logout","account")
def safe_url(url, host):
    p=urlparse(url)
    return p.scheme=="https" and p.hostname==host and not any(x in p.path.lower() for x in BLOCKED)

async def crawl_read_only(start_url, max_pages=None):
    # Only the allowlisted staging copy is crawlable. GET-only: no clicks, form submissions or authentication.
    host=settings.assert_staging_target(start_url)
    limit=min(max_pages or settings.crawl_max_pages,settings.crawl_max_pages)
    seen=set(); queue=deque([start_url]); pages=[]
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        auth = None
        if settings.staging_basic_auth_user and settings.staging_basic_auth_password:
            auth = {"username": settings.staging_basic_auth_user, "password": settings.staging_basic_auth_password}
        context=await browser.new_context(java_script_enabled=True, http_credentials=auth)
        page=await context.new_page()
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
        await context.close(); await browser.close()
    return pages
