# Workspace-scoped analytics

This branch adds a first implementation of separate website analytics connections per workspace. It is not deployed and its database migration has not been applied.

## Behavior in this branch

- The dashboard lists the workspaces the signed-in user belongs to and sends the selected workspace on API requests.
- The backend checks that membership before each workspace-scoped action.
- Only a workspace owner can start or remove provider connections, or change property IDs. Other members of that same workspace can read its reports.
- Google OAuth requests only `analytics.readonly` and `webmasters.readonly`. Its refresh token is encrypted with a server-only Fernet key. The browser never receives the refresh token.
- A workspace owner can connect a Clarity project using that project's Data Export token. The API checks the token, encrypts it on the server and never returns it. The app fetches only aggregated Clarity data for the last 24 hours on a manual dashboard request, at most once every three hours per workspace. Connecting the token performs one validation request. The entered project ID is a label; the Clarity export response does not let the app independently verify that label against the project-scoped token.
- GA4 and Search Console reports query the property IDs configured on that workspace's Google connection. Search Console returns page-level results, not raw query terms.
- The older global service-account settings are no longer used by these report routes.

## Server setup needed before a workspace can connect

1. Apply `backend/migrations/003_workspace_analytics_connections.sql` to an isolated database after review. It has not been run against the live database.
2. Configure a Google OAuth web client with the redirect URI exactly matching `GOOGLE_OAUTH_REDIRECT_URI`. Enable the Google Analytics Data API and Search Console API, and set the Google client ID and secret on the backend only.
3. Set `ANALYTICS_ENCRYPTION_KEY` to a generated Fernet key in backend secret storage. Never put this value in the dashboard environment or repository.
4. Set `DASHBOARD_PUBLIC_URL` to the dashboard origin so Google returns owners to the app after consent.
5. The owner signs into a workspace, connects Google, and enters the GA4 Property ID and/or Search Console property that their Google account can read.
6. The owner enters a Clarity project ID and Data Export token created by that project's administrator.

Clarity allows at most 10 export requests per project per day and only the most recent 1–3 days. This UI requests one day, limits app requests to once every three hours, and does not poll automatically. Connecting a token uses one validation request.

## Remaining verification and product work

- Add automated two-workspace tests for owner, member and non-member access, including workspace-header swapping and attempted cross-tenant property IDs.
- Verify the Google consent screen, callback URL, token refresh, reconnect, revocation and each provider's read permissions in an isolated test project.
- Ensure reverse-proxy and application access logs do not retain Google OAuth callback query parameters (authorization code and state) before deployment.
- Add rate control and a cached daily metrics table before enabling Clarity for multiple users.
- Add invitation/workspace provisioning and human-readable workspace names.
- Review database privileges and existing writers, then get approval before applying the migration or deploying.

No live policy, grant, database record, deployment or connected provider was changed as part of this branch. Automated tests were not run.
