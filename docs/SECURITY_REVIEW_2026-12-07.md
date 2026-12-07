# Security review — 2026-12-07

## Decision

**Not approved for public deployment or untrusted customer imports.** The current CI result proves that the code compiles, the current tests pass, and the preview image/configuration build. It does not establish production security or a running service.

The live site `valkenburgverhalen.nl` has not been changed.

## Verified blockers

### Critical — SSRF / DNS rebinding
`backend/app/services/snapshot.py` calls `_assert_public_dns()` before making a request, but the HTTP client resolves the hostname independently when connecting. The DNS answer can change between validation and connection. Rechecking the hostname before each request does not pin the validated IP to the actual socket. A hostile domain could therefore attempt to reach private, loopback, link-local, or cloud-metadata addresses.

**Required remediation:** route all crawler traffic through a dedicated egress proxy or custom transport that resolves once, validates every returned address, pins the selected public IP for the TLS connection while preserving hostname/SNI verification, and revalidates every redirect. Enforce private-range denial at the network layer as a second control. Do not expose public import until this is implemented and tested.

### High — API has no customer authentication/authorization
The static `IMPORT_API_TOKEN` is checked only by website import routes. Routes for runs, approvals, analytics, personas and run results have no user authentication or per-workspace authorization. Workspace filtering alone is not an identity boundary. The import token is a shared service credential, not customer identity.

**Required remediation:** implement authenticated users and workspace membership/role checks on every non-health API route. Keep service credentials server-side. Add negative tests for anonymous users and cross-workspace object IDs.

### High — response bodies are buffered before size enforcement
The snapshot fetcher uses `await client.get()` and then checks `len(response.content)`. The body is therefore buffered before the 5 MB and total-byte limits are enforced. Compressed responses can also expand substantially. This weakens the intended resource bounds.

**Required remediation:** stream response bodies, enforce limits while reading decompressed chunks, reject unsupported encodings/content types, and abort immediately on limit breach. Add tests for oversized chunked and compressed responses.

### High — local disk storage is not a production persistence model
Snapshots use a local filesystem path and a Docker named volume. This is acceptable for local development but does not provide production-grade durability, tenant isolation, retention/deletion, or access control on a hosted multi-instance service.

**Required remediation:** use private object storage with workspace-scoped keys and service-only access; implement retention and deletion; issue short-lived authenticated preview access on a dedicated HTTPS origin.

### Medium — import verification and operational controls
The verification challenge is stored as plaintext in the database, has no expiry or attempt limit, and the import flow is protected by one shared token. There is no demonstrated abuse throttling or quota system.

**Required remediation:** store a hash of the verification challenge, add expiry and attempt limits, rate-limit import and verification endpoints, and enforce per-workspace page/byte/time quotas.

### Medium — static snapshot fidelity
CSS files are saved, but nested CSS asset references (for example `url(...)` and `@import`) are not rewritten into the snapshot namespace. Some imported pages will therefore render incompletely in the isolated preview. Query-string variants of assets and content-type validation also need explicit coverage.

**Required remediation:** parse and rewrite CSS references safely, validate MIME types against file extensions, and add fixtures for nested assets, fonts, images, query strings and malformed content.

## Positive controls verified in source

- HTTPS-only import URLs, no URL credentials, default HTTPS port only.
- Localhost, selected internal hostnames and literal IP addresses are rejected at initial validation.
- Same-origin crawl and redirect checks are present.
- Page, asset and byte counters exist; requests are sequential with a delay.
- Scripts, frames and refresh redirects are removed from saved HTML; forms are disabled; external links are neutralized.
- Preview Nginx serves read-only GET/HEAD paths and applies a restrictive CSP and security headers.
- Snapshot storage path resolution checks that the resolved destination remains beneath the configured root.
- Current integration tests cover a basic same-origin capture, script/form removal, external-link neutralization, CSS file capture, query variants and a private-DNS rejection case.

These controls are useful but do not close the blockers above.

## Deployment gate

Do not create a public Render service or enable customer imports until all of the following are true:

1. SSRF protection is implemented at transport and network layers and has adversarial tests.
2. API authentication and workspace authorization cover every protected route.
3. Streaming size limits and decompression protections are tested.
4. Private durable object storage, preview authorization, retention and deletion are implemented.
5. Verification expiry, throttling and quotas are implemented.
6. CSS asset rewriting and import fidelity tests pass.
7. Required secrets are entered directly into the relevant provider dashboards; never paste them into chat or commit them.
8. Staging credentials are configured securely before attempting a staging-only crawl.

## Current operational status

- Latest GitHub Actions run `47826897242`: backend and preview jobs succeeded.
- Render workspace exists, but no Render services were found.
- No live import or staging import has been performed.
- No live website files or settings were modified.
