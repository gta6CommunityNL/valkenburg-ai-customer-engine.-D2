-- Private object bucket for website snapshots.
-- The backend accesses it with a server-only service role key. No public policies
-- are created; browser preview requests are authorized by the FastAPI workspace
-- membership check before objects are read.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'vv-private-snapshots',
  'vv-private-snapshots',
  false,
  5000000,
  array[
    'text/html',
    'text/css',
    'text/plain',
    'application/json',
    'image/png',
    'image/jpeg',
    'image/gif',
    'image/webp',
    'image/avif',
    'image/svg+xml',
    'image/x-icon',
    'font/woff',
    'font/woff2',
    'font/ttf',
    'font/otf',
    'application/font-woff',
    'application/octet-stream'
  ]
)
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;
