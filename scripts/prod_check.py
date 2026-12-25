"""Validate required launch settings before building or starting services."""

import os
from urllib.parse import urlsplit


def main():
    fields = [
        "NILE_DOMAIN",
        "NILE_SITE_URL",
        "DJANGO_ALLOWED_HOSTS",
        "DJANGO_SECRET_KEY",
        "POSTGRES_PASSWORD",
        "REDIS_PASSWORD",
        "REDIS_URL",
        "CELERY_BROKER_URL",
    ]
    invalid = [key for key in fields if not os.environ.get(key) or "SET_ME" in os.environ[key]]
    if invalid:
        raise SystemExit("Set real values for: " + ", ".join(invalid))
    expected = os.environ["NILE_DOMAIN"]
    uri = urlsplit(os.environ["NILE_SITE_URL"])
    if not (
        uri.scheme == "https"
        and uri.netloc == expected
        and uri.path in {"", "/"}
        and not uri.query
        and not uri.fragment
    ):
        raise SystemExit("Production site URL must be https:// followed by the NILE_DOMAIN alone")
    if (
        expected not in os.environ["DJANGO_ALLOWED_HOSTS"].split(",")
        or "*" in os.environ["DJANGO_ALLOWED_HOSTS"]
    ):
        raise SystemExit("Set the VPS domain explicitly in Django allowed hosts")
    if len(os.environ["DJANGO_SECRET_KEY"]) < 50:
        raise SystemExit("Use a strong random Django secret")
    if os.environ.get("STRIPE_MODE") == "live" and os.environ.get("NILE_OPERATOR_LIVE_APPROVAL") != "1":
        raise SystemExit("Complete the payment go-live checklist before turning on live mode")
    print("Production environment shape passed. Verify providers and TLS on staging separately.")


if __name__ == "__main__":
    main()
