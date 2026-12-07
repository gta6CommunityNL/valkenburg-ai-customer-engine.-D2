# Website Import & Snapshot Engine — MVP specification

## Product boundary
This is the foundation of the AI Website Optimization Platform. It imports a site into an isolated, static snapshot. SEO, customer-journey, conversion, accessibility and performance analysis are separate modules that consume the same snapshot later.

## User flow
1. User enters an HTTPS website URL.
2. The service normalizes the origin and performs a safe reachability check.
3. The service issues a one-time ownership challenge.
4. The user proves control of the domain by publishing a DNS TXT record or a well-known verification file.
5. The importer crawls only same-origin public pages, using GET requests, with conservative rate limits and strict page/byte/time limits.
6. It downloads same-origin page assets and rewrites references to local snapshot paths.
7. It creates a versioned snapshot and serves it from a separate origin with no outbound network access.
8. The user sees an import report: copied pages/assets, skipped dynamic features, errors, and snapshot readiness.

## Two account scenarios
- Internal owner: same import flow; the workspace can be pre-authorized by an administrator.
- Customer: customer independently submits the URL and completes domain-control verification. A user-entered checkbox alone is not proof of ownership.

## Isolation and safety requirements
- HTTPS only; reject credentials in URLs, IP-literal hosts, nonstandard ports, localhost, private, loopback, link-local, multicast and reserved IP ranges.
- Revalidate DNS and every redirect; do not follow redirects to a different origin without a new ownership check.
- Same-origin only for HTML and assets by default. Never fetch arbitrary third-party resources.
- GET/HEAD only. Do not submit forms, execute checkout, create accounts, send email, post messages, or call production APIs.
- Block analytics, tag managers, ads, pixels, session replay and telemetry endpoints. Never emit synthetic GA4 events.
- Respect crawl-delay where present, cap concurrency at one, default delay 1.5 seconds, and enforce page, asset, response-size and total-time limits.
- Treat imported HTML/JS as untrusted. Serve snapshots on a separate origin, with restrictive CSP and no credentials/cookies shared with the source site.
- Do not copy databases, authenticated areas, private customer data or secrets.
- Snapshot storage must be tenant-isolated, encrypted at rest, access-controlled and have retention/deletion controls. Render ephemeral filesystem is not acceptable for durable customer snapshots.

## MVP limitations
Static sites are the first supported target. Sites requiring login, server-side sessions, external APIs, personalization, payment or booking flows will be marked partially captured; their live integrations will not be replayed. A snapshot is a testing artifact, not a fully functioning clone of every backend.

## Acceptance criteria
- A customer cannot import a domain without completing domain-control verification.
- Every page and asset in a snapshot is same-origin and traceable to its source URL.
- No analytics/advertising/telemetry requests are emitted by the importer or snapshot viewer.
- Snapshot viewer cannot contact production or arbitrary internet destinations.
- Import report explicitly identifies missing pages, blocked resources and dynamic features.
- Re-import creates a new immutable version; prior versions remain isolated until retention expiry.
