# Valkenburg AI Customer Engine — Local Prototype

A local-first prototype for read-only website analysis, synthetic visitor simulations and secure static website snapshots.

## Cost-first development

The default development workflow uses:
- Docker Compose for the API, local PostgreSQL, dashboard and egress proxy.
- The existing Supabase project for browser sign-in and private snapshot storage.
- GitHub Actions for builds and tests.

No Render services are required. No paid hosting is started by this repository. Leave `OPENAI_API_KEY` empty to use deterministic fallback findings; adding a real OpenAI key may incur API charges.

## Local setup

1. Install Docker Desktop (or Docker Engine with the Compose plugin).
2. Copy `.env.example` to `.env`.
3. In the Supabase Dashboard, open **Authentication → Users** and copy the UUID of the account you will use to sign in into `LOCAL_DEV_USER_ID` in your local `.env`.
4. Fill in `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. These are needed for browser login and backend token validation.
5. For private website snapshots, also set `SUPABASE_SERVICE_ROLE_KEY`. Keep it only in the local `.env`; never use a `NEXT_PUBLIC_*` variable for this key.
6. Ensure the private Storage bucket `vv-private-snapshots` exists in the Supabase project. Migration `backend/migrations/002_private_snapshot_storage.sql` defines it.
7. Optional: fill in the Cloudways staging Basic Auth username and password. Without them, the password-protected staging site cannot be crawled.
8. Run `docker compose config` to validate the local Compose configuration.
9. Start with `docker compose up --build`.
10. Open the dashboard at `http://localhost:3000` and API health at `http://localhost:8000/health`.

The local API creates its own `vv_engine` tables and a local-only `public.workspace_members` table on first startup. It grants the configured Supabase user UUID owner access only in this local database. The local PostgreSQL data stays in the Docker volume `pgdata`; it is separate from the hosted Supabase database.

## Prototype acceptance checks

- Dashboard login succeeds with the configured Supabase user.
- Backend validates the Supabase access token.
- Local workspace membership is enforced by the API.
- Read-only analysis can be started against the explicitly allowlisted staging host.
- Website import requires DNS ownership verification.
- Snapshots are uploaded to the private Supabase Storage bucket and served only through workspace-authorized API routes.
- Users outside the local workspace are denied.
- No production write or publishing connector is included.

## Security and cost boundaries

- The crawler accepts only the configured HTTPS staging host.
- Egress from the API uses the controlled CONNECT proxy; the API has no direct external network route in Compose.
- The browser receives only the Supabase URL and publishable key.
- The service-role key remains backend-only.
- No production write or publishing connector is included.
- Analytics adapters are read-only and need separately configured credentials.
- Synthetic personas are hypotheses, not actual customer records.
- Never commit `.env`, passwords, API keys, service-account files or other secrets.
- The hosted Supabase free-tier limits still apply. Check current usage before importing large websites.
- Website import and snapshot storage use Supabase private Storage, not the local filesystem.

## Current limitations

- The Cloudways staging site is password-protected; crawler testing requires valid Basic Auth credentials.
- Full AI persona analysis requires an OpenAI API key and can incur usage costs. Keep it unset for free deterministic fallback mode.
- GA4 and Search Console need separately configured read-only credentials.
- This is a local prototype, not a production deployment. Do not expose the local API or database publicly.

See `docs/WEBSITE_IMPORT_SNAPSHOT_SPEC.md` and `docs/PRIVATE_SNAPSHOT_STORAGE.md` for the detailed import and storage boundaries.


Local startup validation is exercised by the `Smoke-test local prototype stack` GitHub Actions step on pushes to `main`.


## Workspace-scoped analytics (draft)

The current branch adds workspace selection and separate owner-connected GA4, Search Console, and Clarity connections. See [docs/WORKSPACE_ANALYTICS_ISOLATION.md](docs/WORKSPACE_ANALYTICS_ISOLATION.md) for server configuration and remaining validation. Migration `003_workspace_analytics_connections.sql` is not applied; this branch is not deployed.
