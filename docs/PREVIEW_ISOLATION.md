# Isolated snapshot storage and preview

## Development deployment
- Backend writes immutable snapshot versions under `SNAPSHOT_STORAGE_DIR`.
- Docker Compose mounts a persistent named volume at that path.
- A separate Nginx preview container mounts the same volume read-only.
- Preview runs on a separate origin/port (default local URL: http://localhost:8081).
- Nginx applies a restrictive Content-Security-Policy: no scripts, network connections, forms, frames, objects or external assets. It serves only GET/HEAD.
- The snapshot HTML builder removes scripts, frames, noscript and forms. Same-origin links/assets are rewritten to the snapshot prefix.

## Production requirements (not yet implemented)
- Replace local named volume with private object storage or persistent encrypted volume.
- Put preview on a dedicated hostname, separate from the application and source website.
- Add a signed, short-lived preview token or authenticated reverse proxy. Opaque UUID paths are not a complete authorization system.
- Enforce egress restrictions at the network layer for the snapshot viewer and import worker.
- Add tenant-level storage policies, retention/deletion, quotas, malware scanning and audit logs.
- Do not use Render ephemeral filesystem for customer snapshots.

## Known limitation
The MVP snapshot is static. JavaScript applications, API-driven pages, authenticated areas and transactional flows are not replayed. A report must identify missing dynamic functionality.


## Local development
Run `docker compose up --build`. The API writes snapshots to the named `snapshots` volume. The separate preview container mounts that volume read-only and serves snapshots on port 8081 with a restrictive CSP. This local setup is a development proof, not a customer-ready hosted deployment.
