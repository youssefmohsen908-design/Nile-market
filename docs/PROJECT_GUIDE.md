# Nile Market project guide

A bilingual Egypt-focused storefront built with Python 3.12, Django 5.2 LTS, PostgreSQL 16, and plain HTML, CSS and JavaScript. Arabic is the default and uses RTL; English uses LTR. The codebase, filenames and documentation are in English. The shopping assistant supports both languages.

![Nile Market desktop storefront](../docs/screenshots/home-en.png)

Latest revision: [mobile homepage in Arabic](../docs/screenshots/storefront-1.0.1/home-ar-phone.png), [the same view in English](../docs/screenshots/storefront-1.0.1/home-en-phone.png), [iPad-size catalog](../docs/screenshots/storefront-1.0.1/electronics-en-ipad.png), and [laptop checkout](../docs/screenshots/storefront-1.0.1/checkout-en-laptop.png). See [responsive and language verification](../docs/STOREFRONT_1_0_1.md).

Original staging evidence: [Arabic electronics](../docs/screenshots/electronics-ar-desktop.png) · [English electronics](../docs/screenshots/electronics-en-desktop.png) · [Arabic mobile checkout](../docs/screenshots/checkout-ar-mobile.png) · [email verification](../docs/screenshots/verification-ar.png) · [operations dashboard](../docs/screenshots/operations.png).

## Run the standard development storefront

```sh
docker compose up --build -d
docker compose exec web python backend/manage.py seed_reference
docker compose exec web python backend/manage.py createsuperuser
```

Open `http://localhost:8000/` and `http://localhost:8000/admin/`. The site starts in Arabic. Use the **English / العربية** button in the page header to switch the storefront. The browser remembers the choice, and store navigation, catalog prices and labels, assistant output, checkout and account screens follow it. The sample database is optional and can be changed from the admin. It includes **18 products across eight departments**: electronics, fashion, shoes, vegetables, fruit, meat and poultry, dairy, and groceries. The four reference electronics retain their prices: Wave 1,499 EGP, Pebble 899 EGP, Pulse 1,299 EGP and Drift 749 EGP. The fourteen new products, their prices, stock, and artwork are demonstration data. The demo uses cash on delivery in a local sandbox; it does not contact a payment provider, send deliveries or create live offers. Reference products are hidden and cannot be purchased in production. Start production with a fresh database and enter real inventory, policies and delivery settings.

## What is implemented

- PostgreSQL catalog, multilingual search by title/category/brand/SKU, filters, pagination, product galleries, quick view, stock and moderated reviews.
- Guest and account carts, cart merge on sign-in, wishlist, checkout review, server-calculated decimal totals, inventory locks, order tracking and order history.
- Email verification, reset, profile, addresses and isolated account data. Development mail prints to the console. Real SMTP must be configured before customer sign-up on a VPS.
- Separate operations dashboard, staff groups, inventory adjustments, order status transitions, catalog/content editing, support replies, return requests and auditable refund requests.
- Provider-hosted Stripe checkout, verified webhook transitions and full card refund workflow. Off by default. No live payment has been made. The default assistant performs local database lookups with no API key; optional hosted intent classification never gets direct access to database tools.
- Redis throttling and Celery background tasks, including support email notification work and housekeeping. The reply itself and its in-app notification commit together before optional email enqueue.
- Server-rendered bilingual pages, canonical and alternate links, product markup, sitemap and a staging `noindex` default.

## Layout

```text
backend/           Django settings, domain apps, template tags and migrations
frontend/          Django HTML, CSS, JavaScript, local fonts, localized resources
admin/             Operations templates and styling, separate from the storefront
nginx/             TLS reverse proxy and ACME webroot
scripts/           Browser checks, deploy preflight, and encrypted database backup
tests/             PostgreSQL integration, security and contention checks
docs/              API schema, test evidence and owner launch notes
.github/           CI and dependency update configuration
```

## Maintainer docs

- [Environment setup](../ENVIRONMENT_SETUP.md) and [testing](../TESTING.md)
- [Architecture](../ARCHITECTURE.md), [scaling plan](../docs/SCALING.md), and [API](../API_DOCUMENTATION.md)
- [Hostinger VPS deployment](../DEPLOYMENT.md), [backup and restore](../BACKUP_AND_RESTORE.md), and [discovery](../docs/DISCOVERY.md)
- [Security](../SECURITY.md), [security audit](../SECURITY_AUDIT.md), [source audit](../PROJECT_AUDIT.md), and [release work](../IMPLEMENTATION_PLAN.md)

**Release status:** prepared for a private repository and local development. See the [desktop walkthrough](WALKTHROUGH.md) and [publication review](PUBLICATION.md) before a GitHub upload. No GitHub publication or Hostinger deployment has been performed. Do not treat this as a verified public launch, regulatory approval, proof against all vulnerabilities, or proof of 100 million active/concurrent users. See the release checks before taking real orders.
