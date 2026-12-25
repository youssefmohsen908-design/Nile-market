# Deploy to a Hostinger VPS

This is a target deployment guide, not a report that a server was configured. Use a Hostinger VPS with a supported Linux distribution and a maintained Docker Engine/Compose v2, not a static hosting plan. [Hostinger VPS Docker documentation](https://www.hostinger.com/support/12040815-how-to-deploy-your-first-container-with-hostinger-docker-manager/) describes the supported Compose workflow. The commands below use SSH and a private clone so secrets stay on the VPS. Keep the initial deployment private or access-controlled.

## Prepare

1. Install Docker and Compose from the supported distribution or Docker repository, install an SSH public key, and use a non-root operator with `sudo` as appropriate. Preserve a separate tested SSH session before disabling password or root access. Enable unattended OS security updates where suitable.
2. Point the chosen DNS `A` record at the VPS. Add `AAAA` only if IPv6 is routed on the server and allowed through the firewall. Confirm it resolves before requesting TLS. Allow ingress on 80/443 and restrict SSH to approved administrators or a VPN. PostgreSQL, Redis and Gunicorn are not published by Compose. Before adding ports to Compose, review Docker firewall interactions.
3. Clone the private source. Keep `NILE_INDEXABLE=0`, `STRIPE_MODE=off`, and `AI_PROVIDER=local`. Copy `.env.example` to `.env`, `chmod 600 .env`, then set every required value with a local editor. Use an environment-compatible random URL-safe secret for Redis and the matching Redis URLs. `NILE_DOMAIN`, `NILE_SITE_URL`, allowed hosts and CSRF origins must agree. Do not put secrets in a command-line history, ticket, README or public GitHub Actions variable. Values in `.env` must be valid Docker Compose dotenv syntax. For the check command, use only a shell-safe file if sourcing it, or pass the variables through Compose to the running app.
4. Before starting Nginx the first time, issue a Let's Encrypt certificate. Example after validating DNS and freeing port 80: `sudo certbot certonly --standalone -d shop.example.com` (replace the domain). The container mounts `/etc/letsencrypt` read-only; no private key enters the source. Configure subsequent Certbot renewals to use the mounted `nginx/acme` webroot (absolute clone path), and a deploy hook that reloads Nginx. Run `certbot renew --dry-run` to verify the chosen setup. Keep HSTS preload off until deliberately evaluated with all subdomains.

## Build and start

```sh
f=docker-compose.prod.yml
docker compose -f "$f" config --quiet
docker compose -f "$f" build --pull
docker compose -f "$f" up -d db redis
docker compose -f "$f" run --rm web python scripts/prod_check.py
docker compose -f "$f" run --rm web python backend/manage.py check --deploy --fail-level ERROR
docker compose -f "$f" run --rm web python backend/manage.py migrate --noinput
docker compose -f "$f" run --rm web python backend/manage.py setup_roles
docker compose -f "$f" run --rm web python backend/manage.py createsuperuser
docker compose -f "$f" up -d
docker compose -f "$f" ps
docker compose -f "$f" logs --tail=75 web worker beat nginx
```

Django runs `collectstatic` before starting Gunicorn. The HSTS preload warning is intentional while opt-in is disabled. Use a local administrative route to check `/healthz/` inside the Docker network; it is not exposed publicly. From the intended client route, check TLS, Arabic/English storefront pages, private account responses and hashed static assets. Create and verify a real staff account through authorized channels. Do not reuse demo credentials or development stock. Do not import the demonstration database into production.

## Before real traffic

- Add the actual EGP catalog, delivery regions/fees, seller terms/privacy/returns pages, inventory, approved product media and sales tax policy. Keep cash on delivery disabled until approved. Configure owner-controlled SMTP, domain authentication records and callback monitoring.
- Stripe is not configured by the archive. Verify merchant eligibility, hosted card sessions and local currency for the business. Test locally with test mode and a provider webhook forwarding tool, or make a separate access-restricted staging configuration explicitly dedicated to test mode. In production the storefront does not offer a test-mode link. Subscribe to `checkout.session.completed`, `checkout.session.expired`, `refund.created` and `refund.updated`; configure the account's signing secret for `/payments/stripe/webhook/`. Test genuine payment success, expiry, retries, minor units, refunds and matching reconciliation before the owner enables live mode. Live mode requires production settings, approved live keys and `NILE_OPERATOR_LIVE_APPROVAL=1`. Never swap live and test keys while orders are pending.
- Enable appropriate disk and backup encryption. Keep media, database and backups on separate access-controlled storage if available. Audit network and OS exposure, protect staff behind MFA, and monitor task backlog, payment mismatch spikes, Nginx 4xx/5xx, certificate expiry, database growth and private restore success.
- Before each release: stage the new image and migrations, take an encrypted tested backup, record the previous image digest, update, run checks and retain rollback artifacts. Do not reverse a destructive migration without a verified backup and plan. Declare support levels and provider ownership before switching DNS or advertising capacity.
