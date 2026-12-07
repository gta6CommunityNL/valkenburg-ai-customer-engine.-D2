-- Apply once to the existing Supabase PostgreSQL project.
create table if not exists vv_engine.website_imports (
  id uuid primary key,
  workspace_id uuid not null,
  submitted_url text not null,
  normalized_origin text not null,
  verification_token text not null,
  verification_method text not null default 'dns_txt',
  status text not null default 'pending_verification',
  created_at timestamptz not null default now(),
  verified_at timestamptz,
  latest_snapshot_id uuid
);

create table if not exists vv_engine.website_snapshots (
  id uuid primary key,
  workspace_id uuid not null,
  website_import_id uuid not null references vv_engine.website_imports(id),
  version integer not null,
  storage_key text not null,
  status text not null default 'queued',
  report jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  completed_at timestamptz,
  unique (website_import_id, version)
);

create index if not exists website_imports_workspace_idx on vv_engine.website_imports(workspace_id);
create index if not exists website_snapshots_workspace_idx on vv_engine.website_snapshots(workspace_id);

alter table vv_engine.website_imports enable row level security;
alter table vv_engine.website_snapshots enable row level security;
revoke all on vv_engine.website_imports from anon, authenticated;
revoke all on vv_engine.website_snapshots from anon, authenticated;
grant all on vv_engine.website_imports to service_role;
grant all on vv_engine.website_snapshots to service_role;
