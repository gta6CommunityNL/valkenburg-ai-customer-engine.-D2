# Implementation plan

## Current state
This repository is the staging-first starter for the Valkenburg Verhalen AI Customer Simulation Engine. Supabase schema and synthetic personas have been created separately in the existing project. No Google analytics credentials have been connected.

## Deployment
1. Configure Render to deploy the backend from `backend/` using Python 3.12.
2. Build command: `pip install -r requirements.txt`; start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Set secrets in Render environment variables; never commit `.env`.
4. Configure the Supabase connection using service role key stored only in Render secrets.
5. Keep crawler hostname allowlisted to the Cloudways staging host and use HTTP Basic Auth secrets.
6. Connect GA4 and Search Console in read-only mode after OAuth/service-account permissions are reviewed.
7. Run tests and verify staging before any further action.

## Production safety
Do not deploy write actions against the live WordPress site. No publishing or editing workflow is authorized by this starter. Personas are synthetic hypotheses, not actual customer records.


## Automated-audit traffic isolation (mandatory)
- The crawler may only fetch the allowlisted HTTPS Cloudways staging hostname; it must never browse the production hostname.
- The crawler identifies itself as `ValkenburgVerhalen-AuditBot/1.0`, sends DNT, and runs sequentially with a 1.5-second delay between pages.
- Analytics, tag-manager, advertising-pixel and session-replay endpoints are blocked at the browser network layer. This is important because staging copies can contain the same GA4/GTM identifiers as production.
- No simulated persona may submit forms, click booking/checkout flows, create accounts, send messages, or trigger conversion events.
- GA4 and Search Console integrations are API-only read access; they read aggregate reports and do not send measurement events or automated Google Search queries.
- Crawler requests still appear in web-server/CDN access logs and consume some staging bandwidth. Do not describe this as zero traffic. They are explicitly labelled automated audit requests, not human visitors.
- Do not use the crawler to generate visits, engagement, conversions, backlinks, or ranking signals. That would distort measurement and may violate platform policies.
- Test GA4 DebugView/realtime and server logs on staging before any production analytics integration. Never activate a destructive GA4 exclusion filter just to hide crawler traffic; validate in testing first.


## Step 1 — Website import and snapshot
- Product reframed as an AI Website Optimization Platform; website import is the shared foundation for later SEO, customer-behaviour, conversion, performance and accessibility modules.
- Added `docs/WEBSITE_IMPORT_SNAPSHOT_SPEC.md` and the first backend import API: create a domain-verification request, verify a DNS TXT challenge, then build a bounded static snapshot.
- Added SQL migration `backend/migrations/001_website_import_snapshot.sql`; it must be applied to Supabase before import endpoints can work.
- Set a strong server-only `IMPORT_API_TOKEN`. Do not expose it to browser JavaScript.
- Current snapshot files are written to local disk. This is for controlled development only; customer production requires durable tenant-isolated object storage, authenticated user/workspace access, restricted network egress, and a separate-origin static preview with a restrictive Content-Security-Policy.
- Current snapshot capture is static. It intentionally removes scripts, frames and forms; dynamic API-backed functions are reported as limitations rather than replayed.


## Isolated snapshot preview (development milestone)
- Added a persistent named Docker volume `snapshots` shared by the API (read/write) and a separate Nginx preview container (read-only).
- Preview container runs on local port 8081 and is attached to an internal-only Docker network; browser CSP blocks scripts, external connections, forms, frames and objects. External hyperlinks in snapshots are disabled.
- Preview path is generated per workspace/import/snapshot version and returned in the website import status response.
- The preview is development-only: opaque UUID paths are not a complete customer authorization layer. Before public hosting, add authenticated/signed short-lived preview access, a dedicated HTTPS hostname, durable tenant-isolated storage, retention controls, network egress enforcement and production-grade SSRF/DNS-rebinding protection.
- GitHub Actions workflow added to compile Python, run backend tests, build/test the preview Nginx image and validate Docker Compose. CI status has not yet been confirmed.
