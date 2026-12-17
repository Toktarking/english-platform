"""
Django settings for config project.
"""

import os

from pathlib import Path

import dj_database_url


# =========================================================
# BASE
# =========================================================

BASE_DIR = Path(__file__).resolve().parent.parent


# =========================================================
# SECURITY
# =========================================================

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "django-insecure-local-development-only",
)


DEBUG = (
    os.environ.get(
        "DEBUG",
        "True",
    ).lower()
    ==
    "true"
)


ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
    ".up.railway.app",
    ".sslip.io",
    "gradivo.kz",
    "www.gradivo.kz",
]


CSRF_TRUSTED_ORIGINS = [
    "https://*.up.railway.app",
    "http://*.sslip.io",
    "https://*.sslip.io",
    "https://gradivo.kz",
    "https://www.gradivo.kz",
]


SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)


# =========================================================
# APPLICATIONS
# =========================================================

INSTALLED_APPS = [
    "gradivo_push",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "vocabulary",
    "commitments.apps.CommitmentsConfig",
    "grammar.apps.GrammarConfig",
]


# =========================================================
# MIDDLEWARE
# =========================================================

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.OldDomainRedirectMiddleware",

    "whitenoise.middleware.WhiteNoiseMiddleware",

    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "grammar.activity_middleware.UserActivityDayMiddleware",
    "grammar.course_access_middleware.CourseAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# =========================================================
# URLS / WSGI
# =========================================================

ROOT_URLCONF = "config.urls"


WSGI_APPLICATION = "config.wsgi.application"


# =========================================================
# TEMPLATES
# =========================================================

TEMPLATES = [
    {
        "BACKEND":
            "django.template.backends.django.DjangoTemplates",

        "DIRS": [
            BASE_DIR / "templates",
        ],

        "APP_DIRS":
            True,

        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "grammar.bonus_context.bonus_popup",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# =========================================================
# DATABASE
# =========================================================

DATABASE_URL = os.environ.get(
    "DATABASE_URL"
)


if DATABASE_URL:

    DATABASES = {
        "default":
            dj_database_url.parse(
                DATABASE_URL,
                conn_max_age=600,
            )
    }

else:

    DATABASES = {
        "default": {
            "ENGINE":
                "django.db.backends.sqlite3",

            "NAME":
                BASE_DIR / "db.sqlite3",
        }
    }


# =========================================================
# PASSWORD VALIDATION
# =========================================================

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME":
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator",
    },
    {
        "NAME":
            "django.contrib.auth.password_validation."
            "MinimumLengthValidator",
    },
    {
        "NAME":
            "django.contrib.auth.password_validation."
            "CommonPasswordValidator",
    },
    {
        "NAME":
            "django.contrib.auth.password_validation."
            "NumericPasswordValidator",
    },
]


# =========================================================
# INTERNATIONALIZATION
# =========================================================

LANGUAGE_CODE = "en-us"


TIME_ZONE = "Asia/Almaty"


USE_I18N = True


USE_TZ = True


# =========================================================
# STATIC FILES
# =========================================================

STATIC_URL = "/static/"


STATIC_ROOT = (
    BASE_DIR
    /
    "staticfiles"
)


STORAGES = {

    "default": {
        "BACKEND":
            "django.core.files.storage.FileSystemStorage",
    },

    "staticfiles": {
        "BACKEND":
            "whitenoise.storage."
            "CompressedManifestStaticFilesStorage",
    },

}


# =========================================================
# MEDIA
# =========================================================

MEDIA_URL = "/media/"


MEDIA_ROOT = (
    BASE_DIR
    /
    "media"
)


# =========================================================
# AUTH
# =========================================================

LOGIN_URL = "/accounts/login/"


LOGIN_REDIRECT_URL = "/learn/"


LOGOUT_REDIRECT_URL = "/accounts/login/"


# =========================================================
# DEFAULT PRIMARY KEY
# =========================================================

DEFAULT_AUTO_FIELD = (
    "django.db.models.BigAutoField"
)


# =========================================================
# PRODUCTION SECURITY
# =========================================================

SESSION_COOKIE_SECURE = (
    not DEBUG
)


CSRF_COOKIE_SECURE = (
    not DEBUG
)

# =========================================================
# PRODUCTION ERROR LOGGING
# =========================================================

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,

    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },

    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },

        "django.security": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}



# GRADIVO_COMMERCE_SETTINGS_V1

# Keep disabled until Freedom Pay credentials
# and production callback are tested.
# Independent Grammar / Vocabulary pilot; comma-separated existing usernames.
# Staff always have access. Empty by default for ordinary users.
GRADIVO_INDEPENDENT_PILOT_USERS = os.environ.get("GRADIVO_INDEPENDENT_PILOT_USERS", "")
# Enable new independent courses for all existing and new accounts on production.
GRADIVO_INDEPENDENT_FOR_ALL = os.environ.get("GRADIVO_INDEPENDENT_FOR_ALL", "0").lower() in ("1", "true", "yes", "on")

GRADIVO_PAYWALL_ENABLED = (
    os.environ.get(
        "GRADIVO_PAYWALL_ENABLED",
        "True",
    ).lower()
    ==
    "true"
)

FREEDOMPAY_MERCHANT_ID = (
    os.environ.get(
        "FREEDOMPAY_MERCHANT_ID",
        "",
    )
)

FREEDOMPAY_SECRET_KEY = (
    os.environ.get(
        "FREEDOMPAY_SECRET_KEY",
        "",
    )
)

FREEDOMPAY_API_URL = (
    os.environ.get(
        "FREEDOMPAY_API_URL",
        "https://api.freedompay.kz",
    )
)

# Keep TRUE until real payments are approved.
FREEDOMPAY_TESTING_MODE = (
    os.environ.get(
        "FREEDOMPAY_TESTING_MODE",
        "True",
    ).lower()
    ==
    "true"
)



# GRADIVO_LEGAL_SETTINGS_V1

GRADIVO_BRAND_NAME = os.environ.get(
    "GRADIVO_BRAND_NAME",
    "Gradivo",
)

# Full legal name, for example:
# ИП Иванов Иван Иванович
GRADIVO_LEGAL_NAME = os.environ.get(
    "GRADIVO_LEGAL_NAME",
    "",
)

# ИИН for ИП / БИН for ТОО
GRADIVO_IIN_BIN = os.environ.get(
    "GRADIVO_IIN_BIN",
    "",
)

GRADIVO_LEGAL_ADDRESS = os.environ.get(
    "GRADIVO_LEGAL_ADDRESS",
    "",
)

GRADIVO_SUPPORT_EMAIL = os.environ.get(
    "GRADIVO_SUPPORT_EMAIL",
    "",
)

GRADIVO_SUPPORT_PHONE = os.environ.get(
    "GRADIVO_SUPPORT_PHONE",
    "",
)

# Optional bank / settlement details shown in the offer.
GRADIVO_BANK_DETAILS = os.environ.get(
    "GRADIVO_BANK_DETAILS",
    "",
)

# Example:
# "Республика Казахстан, г. Алматы, дата-центр ..."
# Must reflect the actual storage arrangement.
GRADIVO_DATA_STORAGE_LOCATION = os.environ.get(
    "GRADIVO_DATA_STORAGE_LOCATION",
    "",
)

# Leave blank to use the current host.
GRADIVO_SITE_URL = os.environ.get(
    "GRADIVO_SITE_URL",
    "",
)

GRADIVO_LEGAL_EFFECTIVE_DATE = os.environ.get(
    "GRADIVO_LEGAL_EFFECTIVE_DATE",
    "03.12.2026",
)



# GRADIVO_KASPI_MANUAL_V1

# Kaspi Pay -> Удаленная оплата -> Ссылка для оплаты
KASPI_PAYMENT_URL = os.environ.get(
    "KASPI_PAYMENT_URL",
    "https://pay.kaspi.kz/pay/yuram2ez",
)



# ============================================================
# GRADIVO_TELEGRAM_NOTIFICATIONS_V1
# ============================================================

TELEGRAM_BOT_TOKEN = os.environ.get(
    "TELEGRAM_BOT_TOKEN",
    "",
)

TELEGRAM_ADMIN_CHAT_ID = os.environ.get(
    "TELEGRAM_ADMIN_CHAT_ID",
    "",
)

