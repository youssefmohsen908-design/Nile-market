# Scaling beyond a single VPS

**100 million active users is a planning objective, not a measured capacity.** First define the unit and time period (MAU, DAU, or simultaneous sessions), geographic traffic, cold-cache catalog reads, flash-sale SKU concentration, checkout/payment event rate, message rate, database retention and agreed latency/error objectives. The same MAU can imply radically different peak traffic.

| Phase | Infrastructure and gates |
| --- | --- |
| Pilot | Single Hostinger VPS with monitored deployment, strict SLOs, alerting, database restore drills, approved providers, and a staging load matrix. Monitor stock-lock wait, database connection use, webhook lag, queue age, oldest reservation and error rate. This configuration has no cross-host availability claim. |
| Regional growth | CDN for public media and static, layer-7 protection, horizontal stateless web replicas, separate worker pools, managed private PostgreSQL with failover/PgBouncer, primary authority for inventory/checkout, shared Redis, separate queue and cache instances, S3-style media with private access policies. Public read models can use replicas/outbox; never read checkout consistency from stale replicas. |
| High scale | Introduce domain/warehouse or region partitions only after measuring hotspots, isolate search behind an indexed service, add an event outbox, retry/quarantine queues, backfill and replay tooling, independent reconciliation and privacy regions. For concentrated drops, use admission control per SKU and bound database wait. Test single-writer token design or allocation replicas before cross-region stock mutations. |

Exercise readiness with mixed independent baskets plus one-SKU contention, queue worker death, provider response loss/delay, cache restarts, background job lag and database failover. Measure actual accepted order RPS, p95/p99 and error rates, consistency (zero over-sells and double-confirmations), recovery objectives, and cost. Short local thread tests are integrity checks, not a benchmark for network or platform sizing. Payment and support email are external service capacity dependencies.
