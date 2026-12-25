# Testing Nile Market

For local checks, use a disposable PostgreSQL database. Never run tests against production credentials or its database. The test runner creates a second `test_...` database. Use Redis 7.4 for Docker/worker reproduction.

```sh
export PYTHONPATH="$PWD:$PWD/backend"
python backend/manage.py check
python backend/manage.py makemigrations --check --dry-run
python backend/manage.py test tests --noinput --verbosity 2
python backend/manage.py spectacular --file docs/openapi.yaml --validate --fail-on-warn
```

Browser checks use Playwright locally only. Seed a separate demo database; the script places real database test orders using the demo COD path. Reset it before repeating enough times to deplete stock. Install `playwright==1.66.1`, then `python -m playwright install chromium firefox webkit`, start the development server, and run e.g. `python scripts/browser_smoke.py --browser chromium --all-departments --screenshots /tmp/nile-shots`.

Consult [test evidence](docs/TEST_EVIDENCE.md) for the measured runs. Browser sizes and touch profiles are emulation, not tests on owners' actual phones. The provider tests use fixtures and mock network calls, not a business test account. The encrypted backup drill used synthetic database records and a disposable recovery identity. Live Hostinger/DNS, public payment settlement, email delivery to a real mailbox, container operation on the owner's Linux image and representative load tests are necessary next checks before launch.

See [Storefront 1.0.1 evidence](docs/STOREFRONT_1_0_1.md) for the locale switch browser suite and reproduction steps.

## Desktop walkthrough

See [the walkthrough instructions](docs/WALKTHROUGH.md) for its dedicated database and Playwright checks. The walkthrough blocks checkout submission; the standard development browser tests above exercise the original local COD path. See [release verification](docs/WALKTHROUGH_VERIFICATION.md) for observed results and limits.
