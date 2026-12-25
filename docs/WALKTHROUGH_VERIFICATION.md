# Nile Market 1.1.0 verification

| Check | Result |
| --- | --- |
| PostgreSQL application suite | 35 tests passed: the 31 preserved application/contention checks and four walkthrough-isolation tests. The new tests cover fixture gating, the no-order service guard, the direct loopback restriction and staff challenge expiry/lockout. |
| Desktop walkthrough | Chromium 161, 1440 × 900 CSS pixels, English. The assistant credited Eng. Yousef Mohsen and linked to Electronics. All three swatches were visible; selected Burgundy and its $1,299.00 USD amount carried through the cart and signup to the payment preview. |
| Customer identity and payment | Real customer verification against the local mail inbox, followed by password setup. All four card inputs were empty and disabled. There is no payment form, POST was rejected, and no order was created. No external browser request was made. |
| Staff access | A customer-route staff sign-in did not unlock Operations. The staff session remained locked until the actual inbox code was entered; a wrong code failed. Operations showed only fixture data. |
| Standard storefront | Chromium 161 reran the existing bilingual journeys, switching both ways through the eight departments and ordinary local COD checkout on 390 × 844 phone, 820 × 1180 iPad and 1366 × 768 laptop dimensions. The no-JavaScript switch also passed. |
| Repository checks | Locked packages, Ruff lint and format, Django migration check, and OpenAPI validation. The new Actions job defines a PostgreSQL 16 / Chromium walkthrough on GitHub. |

Local verification used Python 3.12, PostgreSQL 14.25 and a disposable local database. Browser viewports are emulated. Docker Compose and GitHub-hosted workflows were not executed in this environment; the project provides separate Compose and CI definitions targeting PostgreSQL 16. No real SMTP send, live provider checkout, deployment or publication was attempted.

[Walkthrough startup](WALKTHROUGH.md) · [Repository publication checklist](PUBLICATION.md) · [Prior responsive test evidence](STOREFRONT_1_0_1.md)

**Captured screens:** [assistant](screenshots/walkthrough/walkthrough-01-assistant.png) · [Burgundy variant](screenshots/walkthrough/walkthrough-02-burgundy.png) · [empty payment preview](screenshots/walkthrough/walkthrough-03-empty-payment.png) · [staff verification](screenshots/walkthrough/walkthrough-04-admin-code.png) · [Operations](screenshots/walkthrough/walkthrough-05-operations.png).
