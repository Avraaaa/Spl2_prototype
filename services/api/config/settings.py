"""Development defaults. Production requires a reviewed hardened settings deployment."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "not-for-any-deployment")
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost").split(",")]
CSRF_TRUSTED_ORIGINS = [
    x.strip() for x in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:5173").split(",")
]
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "core",
    "domains.tenants",
    "domains.comments",
    "domains.tasks",
    "domains.attachments",
    "domains.accounts",
    "domains.products",
    "domains.issues",
    "domains.audit",
    "domains.notifications",
    "domains.reports",
    "domains.search",
    "domains.feedback",
    "domains.macros",
    "domains.sla",
    "domains.announcements",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "datasoft"),
        "USER": os.getenv("POSTGRES_USER", "datasoft"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("DATABASE_HOST", "localhost"),
        "PORT": os.getenv("DATABASE_PORT", "5432"),
        "CONN_MAX_AGE": 0,
        # Parallel agent-runner tasks each get their own test database (default test_<NAME>).
        "TEST": {"NAME": os.getenv("POSTGRES_TEST_DB") or None},
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
EMAIL_DELIVERY_CONFIGURED = bool(RESEND_API_KEY)
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if EMAIL_DELIVERY_CONFIGURED
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = "smtp.resend.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = "resend"
EMAIL_HOST_PASSWORD = RESEND_API_KEY
DEFAULT_FROM_EMAIL = os.getenv("EMAIL_FROM", "portal@example.test")
EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO", "")
PORTAL_BASE_URL = os.getenv("PORTAL_BASE_URL", "http://localhost:5173").rstrip("/")
PASSWORD_RESET_TTL_MINUTES = int(os.getenv("PASSWORD_RESET_TTL_MINUTES", "30"))
PASSWORD_RESET_RATE_PER_MINUTE = int(os.getenv("PASSWORD_RESET_RATE_PER_MINUTE", "5"))
NOTIFICATION_EMAIL_ENABLED = os.getenv("NOTIFICATION_EMAIL_ENABLED", "1") == "1"
VERIFICATION_REMINDER_DAYS = int(os.getenv("VERIFICATION_REMINDER_DAYS", "3"))
# Discord/Slack alerts: outbox delivery, plus a best-effort immediate send after commit.
ALERT_WEBHOOKS_ENABLED = os.getenv("ALERT_WEBHOOKS_ENABLED", "1") == "1"
ALERT_WEBHOOKS_IMMEDIATE = os.getenv("ALERT_WEBHOOKS_IMMEDIATE", "1") == "1"
SLA_ALERT_LOOKBACK_DAYS = int(os.getenv("SLA_ALERT_LOOKBACK_DAYS", "2"))
SLA_ALERT_MAX_INDIVIDUAL = int(os.getenv("SLA_ALERT_MAX_INDIVIDUAL", "5"))
OUTBOX_MAX_ATTEMPTS = int(os.getenv("OUTBOX_MAX_ATTEMPTS", "5"))
OUTBOX_LEASE_SECONDS = int(os.getenv("OUTBOX_LEASE_SECONDS", "60"))
LOGIN_RATE_PER_MINUTE = int(os.getenv("LOGIN_RATE_PER_MINUTE", "10"))
PASSWORD_CHECK_RATE_PER_MINUTE = int(os.getenv("PASSWORD_CHECK_RATE_PER_MINUTE", "10"))
TEMPORARY_PASSWORD_TTL_HOURS = int(os.getenv("TEMPORARY_PASSWORD_TTL_HOURS", "72"))
MOBILE_TOKEN_TTL_DAYS = int(os.getenv("MOBILE_TOKEN_TTL_DAYS", "30"))
# Explicit allow-list only; no wildcard. Mobile builds talk to the API over HTTPS directly
# (not through a browser Origin), so this only matters for web-adjacent/dev-tool callers.
CORS_ALLOWED_ORIGINS = [
    x.strip()
    for x in os.getenv("DJANGO_CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if x.strip()
]
CORS_ALLOW_CREDENTIALS = True
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "domains.accounts.mobile_auth.MobileTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
        "domains.accounts.permissions.HasPortalAccount",
        "domains.accounts.permissions.PasswordChangeCompleted",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "login": f"{LOGIN_RATE_PER_MINUTE}/min",
        "password_check": f"{PASSWORD_CHECK_RATE_PER_MINUTE}/min",
        "password_reset": f"{PASSWORD_RESET_RATE_PER_MINUTE}/min",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "DataSoft Service Request API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/",
    "ENUM_NAME_OVERRIDES": {
        "InternalTaskStatusEnum": [
            ("todo", "To do"),
            ("in_progress", "In progress"),
            ("done", "Done"),
        ],
        "AlertChannelKindEnum": [("discord", "Discord"), ("slack", "Slack")],
        "OrganizationKindEnum": [("DATASOFT", "DataSoft"), ("BANK", "Client bank")],
    },
}
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
MEDIA_ROOT = BASE_DIR / "media"
if not DEBUG:
    if SECRET_KEY in {
        "not-for-any-deployment",
        "unsafe-development-change-me",
    } or SECRET_KEY.startswith("demo-"):
        raise RuntimeError("A production DJANGO_SECRET_KEY is required")
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
