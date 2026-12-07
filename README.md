# Valkenburg Verhalen — AI Customer Simulation Engine

Source code for version 0.2.1 of the staging-first customer simulation engine.

## Components
- FastAPI backend
- Next.js dashboard starter
- Supabase schema integration (schema `vv_engine`)
- Read-only GA4 and Search Console service adapters
- Staging-only GET crawler with an explicit hostname allowlist
- Synthetic visitor personas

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
