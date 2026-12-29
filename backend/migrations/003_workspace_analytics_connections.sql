-- Workspace-scoped, server-only credentials and provider metadata.
-- Apply only after code review and isolated two-workspace tests.

create schema if not exists vv_engine;

create table if not exists vv_engine.workspace_analytics_connections (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null,
  provider text not null check (provider in ('google', 'clarity')),
  ga4_property_id text,
  gsc_site_url text,
  external_property_id text,
  credential_ciphertext text not null,
  connection_status text not null default 'connected'
    check (connection_status in ('connected', 'needs_reauth', 'paused')),
  granted_scopes jsonb not null default '[]'::jsonb,
  connected_by uuid not null,
  connected_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (workspace_id, provider),
  check (provider <> 'clarity' or external_property_id is not null),
  check (provider <> 'google' or ga4_property_id is not null or gsc_site_url is not null)
);

create index if not exists workspace_analytics_connections_workspace_idx
  on vv_engine.workspace_analytics_connections (workspace_id, provider);

create table if not exists vv_engine.analytics_oauth_states (
  state_hash text primary key,
  workspace_id uuid not null,
  user_id uuid not null,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);

create index if not exists analytics_oauth_states_expiry_idx
  on vv_engine.analytics_oauth_states (expires_at);

alter table vv_engine.workspace_analytics_connections enable row level security;
alter table vv_engine.workspace_analytics_connections force row level security;
alter table vv_engine.analytics_oauth_states enable row level security;
alter table vv_engine.analytics_oauth_states force row level security;

revoke all on vv_engine.workspace_analytics_connections from public, anon, authenticated;
revoke all on vv_engine.analytics_oauth_states from public, anon, authenticated;
grant all on vv_engine.workspace_analytics_connections to service_role;
grant all on vv_engine.analytics_oauth_states to service_role;
