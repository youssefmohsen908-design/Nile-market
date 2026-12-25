# Changelog

## 1.1.0 · 2026-12-24

- Add the English desktop walkthrough from assistant discovery through storefront signup, an empty read-only payment preview and Operations sign-in.
- Isolate the walkthrough in a loopback-only database profile with file-only email, no external providers, no order creation and expiring single-use staff codes.
- Preserve the standard bilingual storefront, existing checkout and historical evidence. Separate the walkthrough setup and repository publication checklist from the stack-only README.

## 1.0.1 staging candidate

- Added a visible, labeled language button to the shared storefront header. It preserves the customer page, filters and login destination, remembers the locale in the browser and keeps the cart in the same session.
- Localized search suggestions, assistant replies and links, and delivery fees. Switching during checkout preserves the in-progress form or review with JavaScript and does not submit the order.
- Improved narrow header, cart, forms and long-content layouts; on phones the order review shows the total above the confirmation step.
- Added separate [cross-viewport and localization evidence](docs/STOREFRONT_1_0_1.md) and repeatable browser checks. No provider or host deployment was run for this update.

## 1.0.0 staging candidate

- First source release of the bilingual Nile Market storefront, separate operations dashboard, and PostgreSQL commerce backend.
- Rebuilt the supplied Nile Market visuals; preserved the four original EGP prices and added demo inventory for the other requested departments.
- Added backend authority checks, signed Stripe events, checkout deduplication and concurrency verification, local bilingual assistant, production service configs, and discovery controls.
- Package prepared for staging. No public release, account configuration or provider settlement claimed.
