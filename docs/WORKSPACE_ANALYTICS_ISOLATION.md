# Workspace-scoped analytics status

This branch adds a safety boundary for the legacy environment-based analytics configuration.

## Current behavior

- Existing `GA4_PROPERTY_ID`, `GSC_SITE_URL`, and Google service-account credentials are treated as belonging only to `VV_WORKSPACE_ID`.
- The GA4 and Search Console API routes return no metric rows for any other workspace.
- The status route reports `not_connected_for_workspace` outside the configured primary workspace.
- Workspace membership is still checked by the existing authenticated backend dependency.
- No live deployment, database migration, or provider credential change is included.

## What this does not implement

This is a guard against showing the same configured property to another tenant. It is not a per-entrepreneur connection flow and does not add a workspace picker to the dashboard. It does not implement Google OAuth, Clarity token storage, provider refresh jobs, or daily per-workspace metrics.

## Next implementation milestones

1. Add workspace-scoped provider metadata and server-only credential references.
2. Add an owner/admin-only connection flow for GA4 and Search Console with explicit Google read-only consent.
3. Add a Clarity project-token flow with encrypted server-side storage and no token return or logging.
4. Add workspace selection to the dashboard and send the selected workspace on every API request.
5. Add isolated tenant tests: workspace A cannot read workspace B metrics or connection status, including when a user changes the workspace header.
6. Review existing writers and apply any approved migrations only after tests pass.

Until those milestones are complete, only the configured primary workspace can use the legacy analytics environment settings. Clarity remains unconnected in this app branch.
