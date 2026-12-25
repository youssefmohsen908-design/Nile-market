# Local test evidence

The results below are for 1.0.0. See [the 1.0.1 evidence](STOREFRONT_1_0_1.md) for the latest localization and device-size verification.

| Check | Result |
| --- | --- |
| Runtime | Python 3.12.16, Django 5.2.20, DRF 3.18.2, PostgreSQL 16.16. Fresh migrations and no unapplied model changes. |
| Automated suite | 28 passed. Covers catalog/SEO, user verification and password reset, staff permissions/dashboard, cart, checkout, private objects and upload validation, review/return/support, newsletter, AI, signed Stripe events, refunds and stock reservation expiry. |
| Checkout contention | 24 parallel service attempts for 5 units: 5 accepted, 19 rejected, final stock 0. A 16-way retry for one key created one order. |
| Payment contention | 16 simultaneous deliveries of one test event created one recorded confirmation. Stripe was not contacted; signature checking uses the pinned SDK and simulated payloads. |
| Browser | Chromium 159.0.8154.58, Firefox 162.0.1, Playwright WebKit 27.2. Each exercised Arabic and English at 390×844, 820×1180 and 1440×900 (18 scenarios) for search, product, add-to-cart, review, submit demo COD order, verification inputs and assistant results. Chromium also visited all eight departments at all sizes. Staff sign-in and the operations dashboard were checked in Chromium. Screenshots from synthetic local runs. |
| Production-style local stack | Packaged Nginx configuration checked with local addresses and a local TLS certificate; real HTTPS response from Gunicorn/Django with HSTS, CSP, staging noindex and hashed assets. PostgreSQL and Redis 7.4.12 were real local processes. A queued task was consumed by Celery against Redis and its expected database change verified. |
| Deployment candidates | Docker Compose v2 parsed both development and production definitions without errors. Full Docker image startup on the target VPS was not performed; local services above were checked independently. `check --deploy` had no error and the intentional opt-in HSTS preload warning. |
| Recovery | Encrypted a demo PostgreSQL dump with age; decrypted and restored into a fresh disposable database, then counted all 18 catalog rows and the 18 synthetic browser orders. No production data involved. |
| Review | Ruff lint and format checks, generated OpenAPI validation, hash-pinned Python dependency scan. One explicitly documented Pillow advisory exception in an unused subsystem; no other reported Python advisories at the time of scan. This does not scan host packages or images. |

Local elapsed durations are machine-specific and not evidence of public capacity. No representative large-scale load test, physical mobile-device test, DNS or real provider reconciliation was performed. The storefront design follows the supplied Nile Market reference layout and art; changes include new departments and intentionally not fabricating public product reviews. See [scaling](SCALING.md) for gates beyond one VPS.
