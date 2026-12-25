import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

ROOT = Path(__file__).resolve().parents[2]
PRODUCTION = os.environ.get("NILE_ENV") == "production"
VIDEO_DEMO = os.environ.get("NILE_RECORD_LOCAL") == "1"
if VIDEO_DEMO and (PRODUCTION or os.environ.get("NILE_ENV") != "walkthrough"):
    raise ImproperlyConfigured("Use the isolated walkthrough launcher; this option is unavailable elsewhere.")
INDEXABLE = os.environ.get("NILE_INDEXABLE") == "1"
DEBUG = not PRODUCTION and os.environ.get("NILE_DEBUG") == "1"


def env_list(key, default=""):
    return [value.strip() for value in os.environ.get(key, default).split(",") if value.strip()]


def required(key, development_default=""):
    value = os.environ.get(key, development_default if not PRODUCTION else "")
    if not value:
        raise ImproperlyConfigured(f"{key} must be set")
    return value


SECRET_KEY = required("DJANGO_SECRET_KEY", "django-insecure-local-development-key-never-use-in-production-only")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "" if PRODUCTION else "localhost,127.0.0.1,testserver")
SITE_URL = required("NILE_SITE_URL", "http://localhost:8000").rstrip("/")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_ORIGINS")
if PRODUCTION and (
    len(SECRET_KEY) < 50
    or "insecure" in SECRET_KEY.lower()
    or "SET_ME" in SECRET_KEY
    or not ALLOWED_HOSTS
    or "*" in ALLOWED_HOSTS
    or urlsplit(SITE_URL).scheme != "https"
    or urlsplit(SITE_URL).hostname not in ALLOWED_HOSTS
    or urlsplit(SITE_URL).username is not None
):
    raise ImproperlyConfigured("Production requires a strong secret, explicit hosts and an HTTPS site URL")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "rest_framework",
    "drf_spectacular",
    "accounts",
    "market",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "market.middleware.SecurityHeaders",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [ROOT / "admin/templates", ROOT / "frontend/templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "market.context.storefront",
                "market.seo.metadata",
            ]
        },
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": required("POSTGRES_DB", "nile_market"),
        "USER": required("POSTGRES_USER", "nile_market"),
        "PASSWORD": required("POSTGRES_PASSWORD", "local-only"),
        "HOST": required("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60 if PRODUCTION else 0,
        "CONN_HEALTH_CHECKS": True,
    }
}
REDIS_URL = os.environ.get("REDIS_URL", "")
if PRODUCTION and (not REDIS_URL or "SET_ME" in REDIS_URL):
    raise ImproperlyConfigured("REDIS_URL is required for shared quotas in production")
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
    if REDIS_URL
    else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
CELERY_TASK_ALWAYS_EAGER = not bool(CELERY_BROKER_URL)
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_TIME_LIMIT = 25
CELERY_BEAT_SCHEDULE = {
    "release-unused-checkouts": {"task": "market.tasks.release_unused_reservations", "schedule": 300.0},
    "trim-assistant-history": {"task": "market.tasks.clean_operational_history", "schedule": 3600.0},
}
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"

LANGUAGE_CODE = "ar"
LANGUAGES = [("ar", _("Arabic")), ("en", _("English"))]
LANGUAGE_COOKIE_AGE = 365 * 24 * 60 * 60
LANGUAGE_COOKIE_SAMESITE = "Lax"
LOCALE_PATHS = [ROOT / "frontend/locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "account"
LOGOUT_REDIRECT_URL = "home"
PASSWORD_RESET_TIMEOUT = 3600

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = Path(os.environ.get("NILE_STATIC_ROOT", ROOT / "staticfiles"))
STATICFILES_DIRS = [ROOT / "frontend/static", ROOT / "admin/static"]
MEDIA_ROOT = Path(os.environ.get("NILE_MEDIA_ROOT", ROOT / "media"))
MEDIA_URL = "/media/"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if PRODUCTION
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}
SECURE_SSL_REDIRECT = PRODUCTION
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if PRODUCTION else None
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "3600")) if PRODUCTION else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = PRODUCTION
SECURE_HSTS_PRELOAD = os.environ.get("DJANGO_HSTS_PRELOAD") == "1" and PRODUCTION
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = LANGUAGE_COOKIE_SECURE = PRODUCTION
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = LANGUAGE_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = LANGUAGE_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_700_000
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_600_000
DATA_UPLOAD_MAX_NUMBER_FILES = 2

EMAIL_HOST = os.environ.get("SMTP_HOST", "")
EMAIL_HOST_USER = os.environ.get("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
EMAIL_PORT = int(os.environ.get("SMTP_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 8
DEFAULT_FROM_EMAIL = os.environ.get("FROM_EMAIL") or "noreply@example.invalid"
SMTP_READY = all((EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, os.environ.get("FROM_EMAIL")))
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if SMTP_READY
    else (
        "django.core.mail.backends.dummy.EmailBackend"
        if PRODUCTION
        else "django.core.mail.backends.console.EmailBackend"
    )
)
MAIL_READY = SMTP_READY or not PRODUCTION
STRIPE_MODE = os.environ.get("STRIPE_MODE", "off")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
if (
    STRIPE_MODE not in {"off", "test", "live"}
    or (
        STRIPE_MODE != "off"
        and (
            not STRIPE_SECRET_KEY.startswith(f"sk_{STRIPE_MODE}_")
            or not STRIPE_WEBHOOK_SECRET.startswith("whsec_")
        )
    )
    or (STRIPE_MODE == "live" and (not PRODUCTION or os.environ.get("NILE_OPERATOR_LIVE_APPROVAL") != "1"))
):
    raise ImproperlyConfigured("Invalid Stripe mode or credentials")

AI_PROVIDER = os.environ.get("AI_PROVIDER", "local")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
AI_MODEL = os.environ.get("AI_MODEL", "")
if AI_PROVIDER not in {"local", "openai"} or (AI_PROVIDER == "openai" and not (AI_API_KEY and AI_MODEL)):
    raise ImproperlyConfigured("Configure an explicit supported assistant provider")
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "80/min", "user": "120/min"},
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "NUM_PROXIES": 1 if PRODUCTION else 0,
}
SPECTACULAR_SETTINGS = {"TITLE": "Nile Market API", "VERSION": "1.0.0", "SERVE_INCLUDE_SCHEMA": False}

if VIDEO_DEMO:
    WALKTHROUGH_BIND = "127.0.0.1:8876"
    db = DATABASES["default"]
    if (
        db["NAME"] != "nile_walkthrough"
        or db["USER"] != "nile_walkthrough"
        or db["HOST"] != "127.0.0.1"
        or str(db["PORT"]) != "55476"
        or not os.environ.get("POSTGRES_PASSWORD")
        or not os.environ.get("DJANGO_SECRET_KEY")
        or len(SECRET_KEY) < 50
        or STRIPE_MODE != "off"
        or EMAIL_HOST
        or AI_PROVIDER != "local"
        or CELERY_BROKER_URL
    ):
        raise ImproperlyConfigured("Walkthrough requires its own local database and no external providers.")
    state = ROOT / ".walkthrough"
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or (os.name != "nt" and state.stat().st_mode & 0o077):
        raise ImproperlyConfigured("The walkthrough state directory must be private and not a symlink.")
    SITE_URL = f"http://{WALKTHROUGH_BIND}"
    ALLOWED_HOSTS = ["127.0.0.1"]
    INDEXABLE = False
    X_FRAME_OPTIONS = "DENY"
    SESSION_COOKIE_NAME = "nile_walkthrough_session"
    CSRF_COOKIE_NAME = "nile_walkthrough_csrf"
    LANGUAGE_CODE = "en"
    LANGUAGE_COOKIE_NAME = "nile_walkthrough_language"
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = str(state / "mail")
    MEDIA_ROOT = state / "media"
    STATIC_ROOT = state / "static"
    MIDDLEWARE.insert(0, "market.middleware.WalkthroughLoopback")
