# Snapshot egress proxy

## Implemented development controls

The snapshot fetcher is configured to use `SNAPSHOT_EGRESS_PROXY_URL` (default: `http://egress-proxy:3128`) and disables environment-derived proxy settings. It does not intentionally fall back to a direct HTTP connection.

The dedicated proxy:
- accepts HTTPS CONNECT requests only;
- accepts DNS hostnames on port 443 only;
- rejects IP literals and malformed/local hostnames;
- resolves DNS once per CONNECT tunnel;
- rejects the entire DNS answer set if any returned IP is not globally routable;
- opens the TCP connection to a validated numeric IP, preventing a second DNS lookup between validation and connect;
- leaves TLS hostname/SNI and certificate verification to the HTTP client;
- has no published host port and runs without Linux capabilities, as a non-root user, read-only filesystem.

The Docker Compose topology puts the API, database, and proxy on an internal network. The proxy additionally joins a separate outbound bridge network. The API has no outbound network of its own in this local Compose topology; snapshot internet access must go through the proxy. The static preview remains on a separate internal-only network.

## Important boundaries

This is a development/staging hardening layer, not a certification of production security:
- Docker Compose isolation is not a substitute for provider-level egress firewall rules in Render or another host.
- The proxy allows connections to globally routable hosts; the application must continue enforcing same-origin URL and redirect policy. It is not a general customer-facing proxy.
- DNS answers can change after a tunnel is established, but the established TCP socket remains pinned to the validated IP. A new tunnel performs a fresh validation.
- The proxy has not yet been subjected to an external penetration test or a full live CONNECT/TLS integration test.
- Customer authentication, workspace membership authorization, persistent private object storage, signed preview access, retention/deletion, rate limits, and quotas remain separate deployment blockers.

## Verification

GitHub Actions now builds the proxy image, parses its Python source, validates the Compose topology, and tests hostname/IP validation. Snapshot integration tests also cover bounded streaming. A green CI run verifies these automated checks only; it does not prove a live Render deployment or a live website import.
