# Private website snapshot storage

## Data flow

1. A workspace owner/editor verifies domain control and starts a bounded static snapshot.
2. The worker writes files into a temporary local directory.
3. The worker uploads each object to the private Supabase bucket `vv-private-snapshots`.
4. The temporary directory is deleted after upload.
5. The API stores only the snapshot object prefix and report in Postgres.
6. A preview request is served by FastAPI only after validating the Supabase session, workspace membership, snapshot ownership, and verified website import.

The Nginx preview container does not mount snapshot files and returns 404 for every request. It is not a data-serving path.

## Required server environment

Set these variables only in the backend service environment:

- `SUPABASE_URL`: project API URL.
- `SUPABASE_PUBLISHABLE_KEY`: publishable key used for Auth user validation.
- `SUPABASE_SERVICE_ROLE_KEY`: service-role secret used by the backend to upload/download private objects.
- `SNAPSHOT_STORAGE_BUCKET=vv-private-snapshots`.
- `SNAPSHOT_PREVIEW_MAX_FILE_BYTES=5000000`.

Never set the service-role key in a browser build, any `NEXT_PUBLIC_*` variable, source control, or client-visible response. Rotate it immediately if it is exposed.

## Storage controls

- Bucket is private, with a 5 MB per-object limit and MIME allowlist.
- No Storage RLS policies grant access to `anon` or `authenticated`; trusted server operations use the service-role key.
- Preview files are streamed through an authenticated FastAPI route; no public object URL or signed URL is returned.
- Preview responses set `Cache-Control: private, no-store`, `nosniff`, restrictive CSP, and disable scripts, forms, frames, and outbound connections.
- Each requested file is checked against the snapshot's workspace and its verified website import.
- Object and relative paths reject traversal segments and backslashes.
- Preview object responses are capped at 5 MB.

## Apply and verify

Migration: `backend/migrations/002_private_snapshot_storage.sql`.

The migration has been applied to Supabase project `jtplhrofftrldouqnbfa`. A read-back query confirmed:
- bucket id/name: `vv-private-snapshots`
- `public=false`
- 5,000,000-byte per-object limit
- expected MIME allowlist

A policy query returned no policies on `storage.objects`. This is intentional for the backend-only service-role access model. Do not add a public read policy.

## Remaining deployment requirements

- Configure the three Supabase environment variables in the backend hosting service. The service-role key is not available in this repository or chat and must not be committed.
- Deploy the backend and run an authenticated end-to-end import/preview test with a real user session.
- Verify that a different workspace member cannot retrieve the object through the API.
- Configure provider-level network and secret access controls.
