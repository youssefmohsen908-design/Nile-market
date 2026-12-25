# Storefront 1.0.1 staging verification

## What changed

- The shared Nile Market header now shows a globe **and a written button** for the other language: `English` or `العربية`. Arabic uses a right-to-left page; English uses a left-to-right page. The browser preference takes effect at `/`. Existing language-specific URLs remain valid, and selecting the other language keeps the same page and its query string. The switch is a CSRF-protected POST and does not require JavaScript to change the storefront language.
- The choice affects the store's own navigation, seeded product/department content, search suggestions, assistant output and result links, forms, prices, delivery and checkout fields. The cart and signed-in session remain shared. Customer-entered text, product identifiers and third-party screens are not machine-translated. Catalog entries, policies and announcements need both language versions from the operator.
- With JavaScript, the current checkout form or review carries over when changing language. Verification and pricing remain server-side. Changing language cannot confirm an order. With JavaScript disabled, the language and cart still carry over, but unsubmitted checkout fields are not carried over. On small screens the checkout review puts the final total before the confirmation button.
- Stripe Checkout opens a provider-controlled site. The in-store order and payment UI are part of Nile Market; the external Stripe screen has its own language/layout rules. This release did not run a Stripe-hosted payment, charge a card or deploy anything. The isolated backend Stripe tests use mocked provider traffic. Stripe configuration reference: <https://docs.stripe.com/api/checkout/sessions/create>.

## Results

| Browser | Viewport sizes (CSS pixels) | Locale coverage |
| --- | --- | --- |
| Chromium 161.0.8219.4 | 320×720, 390×844, 820×1180, 1180×820, 1366×768 | Each size switched between Arabic RTL and English LTR |
| Firefox 162.0.1 | 390×844, 820×1180, 1366×768 | Same sequence at each size |
| Playwright WebKit 27.2 | 390×844, 820×1180, 1366×768 | Same sequence at each size |

11 bilingual journeys in local Playwright viewports, with touch enabled on the phone and tablet sizes. These are emulated dimensions, not physical phones, iPads, laptops or an Apple Safari app test. Each browser also passed the homepage switch with JavaScript disabled. At every tested size the flow navigated from the homepage, switched across all eight department pages, searched, checked the product and assistant, carried an item through the cart, switched checkout details and order review, placed a demo cash-on-delivery order, and reopened the same order in both languages. The suite also covered help, four local policy fixtures, sign-up/login/verification/password-reset screens, wishlist, account, order history, address form, and support list and thread. It checked document direction, usable visibility and no horizontal page overflow after fonts loaded. Payment currency stayed EGP. The app does not ship the QA account, local orders, trial tickets, or fixture policies.

Fresh backend verification: 31 PostgreSQL tests passed using the locked dependencies, including the original commerce and simulated Stripe tests and three added regressions for storefront locale persistence, assistant and suggestion locale, and checkout switching without order creation. Django reported no pending migrations; Ruff and OpenAPI validation passed.

Proof images: [mobile Arabic homepage](screenshots/storefront-1.0.1/home-ar-phone.png), [mobile English homepage](screenshots/storefront-1.0.1/home-en-phone.png), [iPad-size catalog](screenshots/storefront-1.0.1/electronics-en-ipad.png), [mobile review](screenshots/storefront-1.0.1/checkout-en-phone.png) and [laptop review](screenshots/storefront-1.0.1/checkout-en-laptop.png). Any policy links labeled Demo are local test fixtures, not published merchant policies. Order data shown is synthetic.

## Reproduce

Use a disposable PostgreSQL database. Apply migrations and run `python backend/manage.py seed_reference`; enable local development, and start the site at `127.0.0.1:8000`. Create and verify a disposable customer in the Django shell or use the local registration flow and console email backend. Install Playwright separately and run `playwright install --with-deps chromium firefox webkit` where dependencies can be installed. Then run:

```sh
python scripts/browser_localization.py --browser chromium \
  --email qa@example.test --password "$NILE_QA_PASSWORD" \
  --screenshots /tmp/nile-proof
```

Use `--browser firefox` or `--browser webkit` and repeat `--size phone --size ipad --size laptop` for the secondary engine coverage. The browser script creates disposable COD orders and support tickets; do not run it against live data. For the policy route checks, create clearly labeled bilingual local pages with slugs `shipping`, `returns`, `privacy`, and `terms`, and mark them published in the local demo only. Without those fixtures the optional policy route checks are skipped. Reset the disposable stock before repeated runs.
