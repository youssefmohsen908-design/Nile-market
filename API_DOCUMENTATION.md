# API documentation

The versioned interface uses DRF and Django sessions. `GET /api/v1/schema/` returns OpenAPI 3.0. The checked-in [schema](docs/openapi.yaml) can be opened in a local Swagger Editor or any OpenAPI viewer. Import the schema file, not a production session. Authenticated writes require a session and CSRF token; the anonymous assistant also enforces CSRF and limits incoming message length. Responses for owned data are never publicly cached.

| Endpoint | Methods | Access |
| --- | --- | --- |
| `/api/v1/products/`, `/api/v1/products/{slug}/` | GET | Public in-stock/active metadata; paginated list, backend filters |
| `/api/v1/categories/` | GET | Public translated categories |
| `/api/v1/orders/`, `/api/v1/orders/{public_id}/` | GET | Signed-in verified account, owner scope only |
| `/api/v1/cart/` | GET, POST | Signed-in session, validated line changes |
| `/api/v1/assistant/` | POST | Local or hosted intent classification; protected by CSRF/quotas; no admin tools |
| `/payments/stripe/webhook/` | POST | Stripe signature, timestamp, state, amount and mode validation |

Filters: `q`, `department`, repeatable `category`, `brand`, `min`, `max`, `rating`, `stock=1`, `sale=1`, `sort=new|price|price-desc|rating|popular`, `page`, and optional `language=ar|en` for product suggestions. Controlled checkout, address edits, returns, account activation and support writes use CSRF-protected server-rendered routes; they are not exposed in this API version as general-purpose remote mutations. Treat `400`, `403`, `404`, `409`, `429`, and `503` as distinct conditions.

The assistant accepts an optional `language` (`ar` or `en`). The storefront sets it explicitly so replies, prices, and result links use the selected language even if the search text is written in the other one. Clients that omit it still get replies based on the message language.
