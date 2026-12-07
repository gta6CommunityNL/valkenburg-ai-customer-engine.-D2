# AI Website Optimization Platform — Website Import Foundation

Source code for the first website import and isolated static snapshot foundation. The longer-term platform will support multiple independent website analysis modules.

## Components
- FastAPI backend
- Next.js dashboard starter
- Supabase schema integration (schema `vv_engine`)
- Read-only GA4 and Search Console service adapters
- Staging-only GET crawler with an explicit hostname allowlist
- Synthetic visitor personas
- Domain-control verification and bounded static snapshot builder (MVP backend endpoints)

## Local setup
1. Copy `.env.example` to `.env` and fill only the required values.
2. Start the stack with `docker compose up --build`.
3. Open the dashboard at `http://localhost:3000` and API docs at `http://localhost:8000/docs`.

## Safety
- The crawler accepts only the configured HTTPS staging host.
- No production write or publishing connector is included.
- Analytics adapters are read-only and require separately configured credentials.
- Synthetic personas are hypotheses, not actual customer records.
- Never commit `.env`, passwords, API keys, service-account files or other secrets.

See `docs/IMPLEMENTATION_PLAN.md` before connecting hosting or external accounts.

## Website import MVP
See `docs/WEBSITE_IMPORT_SNAPSHOT_SPEC.md` for the flow, safety boundaries and limitations. Apply `backend/migrations/001_website_import_snapshot.sql` to the existing Supabase project before enabling imports. Set `IMPORT_API_TOKEN` only as a server-side secret. Do not expose it through `NEXT_PUBLIC_*` variables. Snapshot files currently use local filesystem storage; configure durable, tenant-isolated storage before deploying for customer use.
