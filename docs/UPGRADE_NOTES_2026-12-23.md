# Aroni upgrade notes — 2026-12-23

## Included in this maintenance upgrade

- Added defensive HTTP response headers to all dashboard/API responses:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: no-referrer`
  - `Cross-Origin-Resource-Policy: same-origin`
- Added `Cache-Control: no-store` to `/api/` responses so PIN-protected
  status, settings and system data are not retained in the browser HTTP cache.
- Reduced server banner disclosure: the HTTP `Server` header no longer
  identifies the Python version.
- Declared JSON response encoding explicitly as UTF-8.
- Added two HTTP integration regression tests for API and dashboard headers.

## Validation

- Original baseline: 290 tests passed.
- Upgraded build: 292 tests passed.
- Python test suite executed successfully in the provided Linux environment.

## Compatibility and limitations

- Existing UI, API routes, configuration format, installer scripts and core
  modules were retained.
- This is a conservative security/maintenance release, not a full rewrite of
  the AI brain or a Windows hardware acceptance test.
- LAN remote mode still uses HTTP on the local network. Use it only on a
  trusted private network; the PIN is an access gate, not transport encryption.
- Windows-only desktop automation, microphone permissions and installer
  behavior still need a final test on the target Windows PC.
