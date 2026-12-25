# Release checkpoints

1. Source intake, database model and preserve the brand reference: implemented as a new build.
2. PostgreSQL-backed store, reference/demo data, customer and operational workflows: implemented and checked locally.
3. Deployment configuration, bilingual discovery, worker wiring, concurrency scenarios and package: prepared; see the separate evidence log.
4. **Owner staging gate:** create a private repository, configure a fresh VPS/domain/SMTP, use a supported merchant account, confirm real policies and approved artwork, seed only approved inventory, and try real provider sandbox flows. This archive does not publish or configure the owner's accounts.
5. **Public launch gate:** independent security review, real-device/mobile-network checks, expected-load tracing and sizing, monitored encrypted restore, rollback drill, staff MFA, delivery/payment/tax and privacy checks, and the business owner's explicit go-ahead. Leave `NILE_INDEXABLE=0` until approved.

Not presented as complete: PayPal or wallet providers, native WebSocket chat, partial refunds/exchange replacement logistics, automated SMTP retry for every notification type, an optional hosted LLM provider's live service behavior, high-availability deployment or the 100-million-user target. Possible follow-ups are to extend these workflows only as the merchant and product requirements are confirmed.
