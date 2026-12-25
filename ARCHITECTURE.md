# Architecture

Nginx terminates HTTPS and overwrites forwarding headers. Gunicorn serves Django. The database holds the catalog, owned customer and support records, immutable order-price snapshots, payments, returns and operational audit rows. Redis holds shared rate limits and backs Celery; it does not decide payments or inventory. A single Celery scheduler dispatches bounded housekeeping. The worker sends support email after a durable notification exists. Deploy site, worker and scheduler together with the same configuration.

## Commerce invariants

- Browser-submitted prices are never used as selling prices. The server computes totals in `Decimal` on review and re-reads before confirmation. If the total differs the customer must review again.
- PostgreSQL transaction-level key locks deduplicate checkout confirmation retries. Sorted row locks cover sold variants and their product prices before stock decrement. Different checkout keys do not take a global lock. Orders snapshot descriptions, units, total and delivery; stock cannot go negative under the database constraint.
- Card payment holds stock until signed payment or expiry. Never-started checkout reservations expire locally after 30 minutes; those for which provider initiation was attempted fail closed until verified provider expiry or operator reconciliation. Checkout and refund requests use stable provider idempotency keys. The browser's return redirect is not proof of payment. Only signed, matching events can confirm payment or a full refund. Refund permission is separate from normal catalog or order permissions.
- The cart uses a signed-in account's persisted rows, or a server-side anonymous session. Guest orders are visible only to their original browser session. The browser support and return flows require a verified account and data ownership. Address and support uploads are not exposed as public media.

## Extending safely

Business transitions live in `backend/market/services.py` and `payments.py`; both the UI and relevant API routes use the same services. Use new migrations, not edits of applied migrations. Add permission, idempotency, failure and ownership tests for new writes. Product and support uploads are capped, fully decoded by a small supported format list, stripped of original filename and metadata and re-encoded. Public and protected media have distinct app routes. The single VPS stores uploads in a persistent volume. Add object storage with private ACLs and pre-authorized access for multi-replica rollout.
