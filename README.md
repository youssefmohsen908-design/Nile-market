<div align="center">

# Nile Market

**A bilingual e-commerce platform for Egypt — Arabic (RTL) and English (LTR).**

Storefront, checkout, order management, customer support and an operations dashboard, built on Django and PostgreSQL.

[Features](#features) · [Quick start](#quick-start) · [Configuration](#configuration) · [Testing](#testing) · [Deployment](#deployment) · [Security](#security)

![Nile Market storefront](docs/screenshots/home-en.png)

</div>

---

## Features

**Storefront**

- Full Arabic and English interface with right-to-left layout, switchable from the header
- Catalog with departments, search across titles, categories, brands and SKUs, filters and pagination
- Product galleries, variants, stock levels, sale pricing and moderated customer reviews
- Responsive layout for phones, tablets and desktops
- Server-rendered pages with canonical and alternate language links, product markup and a sitemap

**Shopping and checkout**

- Guest and signed-in carts; guest carts merge automatically on sign-in
- Wishlist, saved addresses and coupon codes
- Checkout review with totals calculated on the server in exact decimal arithmetic
- Cash on delivery, and optional card payment through Stripe Checkout
- Order tracking and order history

**Accounts**

- Email verification with one-time codes, password reset and profile management
- Each customer sees only their own orders, addresses, tickets and returns

**Support and returns**

- Support tickets with image attachments and threaded replies
- Return requests with reason and photo evidence
- In-app notifications, with optional email updates

**Operations dashboard**

- Role-based staff access with separate view and change permissions
- Inventory adjustments, order status transitions and catalog or content editing
- Support replies, return processing and audited refund requests

**Shopping assistant**

- Bilingual assistant for product search, order status, policies and support routing
- Runs on local database lookups by default; an optional hosted model can be enabled for intent classification only

## Technology stack

| Layer | Technology |
| --- | --- |
| Application | Python 3.12 · Django 5.2 LTS · Django REST Framework |
| Frontend | Django templates · HTML · CSS · vanilla JavaScript |
| Database | PostgreSQL 16 |
| Cache, rate limits, queues | Redis 7 · Celery |
| Payments | Stripe Checkout (webhook-verified) · Cash on delivery |
| API documentation | OpenAPI 3 · drf-spectacular |
| Production serving | Gunicorn · Nginx (TLS termination) · Docker Compose |
| Quality | Django test suite · Ruff · pip-audit · GitHub Actions |

## Repository layout

```
backend/
  config/        Settings, root URLs, Celery and WSGI entry points
  accounts/      Custom user model, verification and account views
  market/        Catalog, cart, checkout, orders, payments, support, admin
frontend/        Storefront templates, static assets, fonts and Arabic translations
admin/           Operations dashboard templates and styles
tests/           Automated test suite
scripts/         Browser test suites, deployment preflight and backup tooling
docker/          Container health probe
nginx/           Production reverse-proxy configuration
docs/            API schema, test evidence, screenshots and guides
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the design and commerce rules, and [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md) for a feature walkthrough.

## Quick start

### Option 1: Docker (recommended)

Requires Docker with Compose v2.

```sh
git clone <your-repository-url> nile-market
cd nile-market
docker compose up --build -d                                       # applies migrations and staff roles automatically
docker compose exec web python backend/manage.py seed_reference   # optional sample catalog
docker compose exec web python backend/manage.py createsuperuser  # enter an email and password
```

| Service | URL |
| --- | --- |
| Storefront | http://localhost:8000/ |
| Operations dashboard | http://localhost:8000/admin/ |

### Option 2: Local Python environment

Requires Python 3.12 and PostgreSQL 16. Full details are in [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md).

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt

export POSTGRES_DB=nile_market POSTGRES_USER=nile_market POSTGRES_HOST=127.0.0.1
export POSTGRES_PASSWORD='your-local-password'
export NILE_DEBUG=1 PYTHONPATH="$PWD:$PWD/backend"

python backend/manage.py migrate
python backend/manage.py setup_roles
python backend/manage.py seed_reference    # optional
python backend/manage.py createsuperuser
python backend/manage.py runserver
```

## Configuration

Configuration is read from environment variables. For production, copy `.env.example` to `.env` and replace every `SET_ME` value.

| Variable | Purpose |
| --- | --- |
| `NILE_ENV` | `production` enables strict startup checks that refuse unsafe settings |
| `DJANGO_SECRET_KEY` | Secret key, at least 50 characters in production |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_ORIGINS` | Explicit hostnames and HTTPS origins |
| `NILE_SITE_URL` | Public HTTPS address of the store |
| `POSTGRES_*` | Database connection settings |
| `REDIS_URL`, `CELERY_BROKER_URL` | Shared rate limits and background jobs (required in production) |
| `SMTP_*`, `FROM_EMAIL` | Outbound email; disabled until a provider is configured |
| `STRIPE_MODE` | `off` (default), `test` or `live`. Live mode also requires explicit operator approval |
| `AI_PROVIDER` | `local` (default, no external calls) or `openai` |

Secrets are never committed. `.env` and other credential files are excluded by `.gitignore` and `.dockerignore`.

## Testing

```sh
export PYTHONPATH="$PWD:$PWD/backend"
python backend/manage.py check
python backend/manage.py makemigrations --check --dry-run
python backend/manage.py test tests --noinput --verbosity 2
python backend/manage.py spectacular --file docs/openapi.yaml --validate --fail-on-warn
```

With the Docker stack running, `make tests` runs the test suite inside the container.

Browser tests use Playwright and are described in [TESTING.md](TESTING.md). Continuous integration (`.github/workflows/ci.yml`) runs linting, migration checks, the test suite, OpenAPI validation, a dependency vulnerability audit and a browser test pass on every push and pull request.

## Deployment

The production topology is a single Linux host running Docker Compose:

- **Nginx** terminates HTTPS and forwards requests to Gunicorn
- **Gunicorn** serves the Django application
- **Celery** workers and a scheduler run background jobs
- **PostgreSQL** and **Redis** run on an internal network with no published ports

Step-by-step instructions are in [DEPLOYMENT.md](DEPLOYMENT.md). Backups are encrypted with `age` and documented in [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md). Growth planning is in [docs/SCALING.md](docs/SCALING.md).

Before going live, configure a real SMTP provider, a Stripe account in test mode, production secrets, and your domain's HTTPS certificate.

## Security

- The application uses Argon2 password hashing, expiring verification codes with attempt limits, CSRF protection, HTTPS-only cookies, a strict Content Security Policy and ownership checks on every customer resource.
- Stripe webhooks are verified by signature, and payment state changes only from signed provider events.
- Uploaded images are decoded, re-encoded and stripped of metadata; customer attachments are never served publicly.

Security policy and vulnerability reporting: [SECURITY.md](SECURITY.md). Audit results and known residual risks: [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

Please report security issues privately rather than opening a public issue.

## Documentation

| Document | Description |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design and commerce invariants |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Public and account API endpoints |
| [docs/openapi.yaml](docs/openapi.yaml) | OpenAPI 3 schema |
| [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md) | Development environment setup |
| [TESTING.md](TESTING.md) | Test strategy and browser test instructions |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Production deployment |
| [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md) | Backup and restore procedures |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

## Contributing

1. Create a branch from `main`.
2. Add or update tests for any behavior change.
3. Run the checks in [Testing](#testing) and make sure they pass.
4. Open a pull request. CI must pass before merging.

New database changes must be made through migrations, never by editing applied migrations.

## License

Copyright © Nile Market. All rights reserved.

No open-source license is granted. The owner must choose a license before the code is redistributed. See [LICENSE](LICENSE) and [docs/PUBLICATION.md](docs/PUBLICATION.md) for the current rights position, including the review of bundled artwork. Bundled fonts (Cairo and Inter) are licensed under the SIL Open Font License 1.1; their notices are in `frontend/static/market/fonts/`.
