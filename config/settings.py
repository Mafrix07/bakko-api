"""
Réglages Bakko API. Aucun secret en dur : tout vient de l'environnement (.env en local).
Voir .env.example pour la liste complète.
"""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

from config.security import HINT, production_problems  # noqa: E402

DEBUG = env.bool("DJANGO_DEBUG", default=False)
# Obligatoires ; le défaut vide laisse le contrôle ci-dessous expliquer quoi corriger.
SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="")
if not SECRET_KEY:
    raise ImproperlyConfigured(f"DJANGO_SECRET_KEY est obligatoire. {HINT}")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"] if DEBUG else [])

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
# L'interface d'administration Django n'est PAS installée : l'équipe Bakko passe par
# les routes de l'app « ops », protégées par rôle et cachées derrière BAKKO_ADMIN_PREFIX.

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.common",
    "apps.auth_api",
    "apps.catalog",
    "apps.wallet",
    "apps.scans",
    "apps.orders",
    "apps.tickets",
    "apps.payouts",
    "apps.ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "auth_api.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Pas de redirection « /chemin » → « /chemin/ » : elle révélerait qu'une route cachée existe.
APPEND_SLASH = False

TEMPLATES: list[dict] = []

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = False  # les transactions sont posées service par service
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Bakko API exige PostgreSQL (verrous FOR UPDATE, ON CONFLICT).")

CACHES = {"default": env.cache("CACHE_URL", default="locmemcache://bakko")}

LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Lome"
USE_I18N = False
USE_TZ = True

# ---------------------------------------------------------------------------
# Sécurité HTTP
# ---------------------------------------------------------------------------

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "no-referrer"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=not DEBUG)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if env.bool("DJANGO_BEHIND_PROXY", default=False) else None
SECURE_HSTS_SECONDS = 0 if DEBUG else env.int("DJANGO_HSTS_SECONDS", default=63072000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# CORS : seulement la PWA. Les jetons voyagent dans l'en-tête Authorization, pas en cookie.
# En local, Vite (port 5180) peut être ouvert par « localhost » ou « 127.0.0.1 » : deux origines distinctes.
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:5180", "http://127.0.0.1:5180"] if DEBUG else []
)
CORS_ALLOW_CREDENTIALS = False
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_HEADERS = ["authorization", "content-type", "accept"]
CORS_ALLOW_METHODS = ["GET", "POST", "PATCH", "DELETE", "OPTIONS"]
CORS_PREFLIGHT_MAX_AGE = 3600

# CSRF ne protège que l'authentification par cookie. Ici : aucun cookie, aucune session,
# le jeton JWT voyage dans l'en-tête Authorization (qu'un site tiers ne peut pas poser).
SILENCED_SYSTEM_CHECKS = ["security.W003"]

DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024  # aucune requête légitime ne dépasse quelques Ko

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    # Fermé par défaut : chaque vue publique le déclare explicitement.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # JSON seulement : pas d'API navigable qui listerait les routes.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_METADATA_CLASS": None,
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env.str("THROTTLE_ANON", default="300/hour"),
        "user": env.str("THROTTLE_USER", default="3000/hour"),
        "otp_request_ip": env.str("THROTTLE_OTP_REQUEST_IP", default="10/hour"),
        "otp_request_phone": env.str("THROTTLE_OTP_REQUEST_PHONE", default="5/hour"),
        "otp_verify": env.str("THROTTLE_OTP_VERIFY", default="20/hour"),
        # Par compte ; le plafond par IP est large, un opérateur mobile y met beaucoup de clients (CGNAT).
        "refresh_user": env.str("THROTTLE_REFRESH_USER", default="30/hour"),
        "refresh_ip": env.str("THROTTLE_REFRESH_IP", default="300/hour"),
        "scan_submit": env.str("THROTTLE_SCAN_SUBMIT", default="30/hour"),
        "payout_request": env.str("THROTTLE_PAYOUT_REQUEST", default="10/hour"),
    },
    "NUM_PROXIES": env.int("DJANGO_NUM_PROXIES", default=0),
    "UNAUTHENTICATED_USER": None,
}

JWT_SIGNING_KEY = env.str("JWT_SIGNING_KEY", default="")  # obligatoire, distincte de DJANGO_SECRET_KEY
if not JWT_SIGNING_KEY:
    raise ImproperlyConfigured(f"JWT_SIGNING_KEY est obligatoire. {HINT}")

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=10)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=30)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "sub",
    "TOKEN_TYPE_CLAIM": "typ",
}

# Un refresh tout juste tourné, représenté dans ce délai (réponse perdue), rend le même couple.
JWT_REFRESH_GRACE_SECONDS = env.int("JWT_REFRESH_GRACE_SECONDS", default=20)
if not 0 <= JWT_REFRESH_GRACE_SECONDS <= 60:
    raise ImproperlyConfigured("JWT_REFRESH_GRACE_SECONDS doit être compris entre 0 et 60.")

# Signature des QR des boutiques (apps/catalog/services/qr.py).
BAKKO_QR_SIGNING_KEY = env.str("BAKKO_QR_SIGNING_KEY", default="")
if not BAKKO_QR_SIGNING_KEY:
    raise ImproperlyConfigured(f"BAKKO_QR_SIGNING_KEY est obligatoire. {HINT}")

# ---------------------------------------------------------------------------
# Règles Bakko (mêmes valeurs que bakko-app/src/services/ticketService.ts)
# ---------------------------------------------------------------------------

BAKKO_TICKET_VALUE_XOF = env.int("BAKKO_TICKET_VALUE_XOF", default=10)
BAKKO_PLATFORM_POINTS = env.int("BAKKO_PLATFORM_POINTS", default=4)
BAKKO_TICKET_MIN_ORDER = env.int("BAKKO_TICKET_MIN_ORDER", default=100)
BAKKO_OFFLINE_MAX_HOURS = env.int("BAKKO_OFFLINE_MAX_HOURS", default=72)
BAKKO_FOUNDER_SEATS = env.int("BAKKO_FOUNDER_SEATS", default=500)
BAKKO_FOUNDER_BONUS_XOF = env.int("BAKKO_FOUNDER_BONUS_XOF", default=500)

# OTP par SMS
BAKKO_OTP_TTL_SECONDS = env.int("BAKKO_OTP_TTL_SECONDS", default=300)
BAKKO_OTP_MAX_ATTEMPTS = env.int("BAKKO_OTP_MAX_ATTEMPTS", default=5)
BAKKO_SMS_GATEWAY = env.str("BAKKO_SMS_GATEWAY", default="console" if DEBUG else "disabled")
# Numéros de test « 22890000001:123456,… » : acceptés seulement si BAKKO_ALLOW_TEST_OTP=true.
BAKKO_ALLOW_TEST_OTP = env.bool("BAKKO_ALLOW_TEST_OTP", default=False)
BAKKO_TEST_OTP = env.dict("BAKKO_TEST_OTP", default={})

# Plafond global de SMS envoyés par jour (heure de Lomé), contre le « SMS pumping ».
BAKKO_SMS_DAILY_GLOBAL_LIMIT = env.int("SMS_DAILY_GLOBAL_LIMIT", default=500)

# ---------------------------------------------------------------------------
# Refus de démarrer en production avec une configuration dangereuse
# (mêmes règles que le system check bakko.E001 / bakko.E002).
# ---------------------------------------------------------------------------

_startup_problems = production_problems(
    debug=DEBUG, secret_key=SECRET_KEY, jwt_key=JWT_SIGNING_KEY, qr_key=BAKKO_QR_SIGNING_KEY,
    allow_test_otp=BAKKO_ALLOW_TEST_OTP,
)
if _startup_problems:
    raise ImproperlyConfigured(
        "Configuration de production refusée :\n- " + "\n- ".join(m for _, m in _startup_problems) + f"\n{HINT}"
    )

# ---------------------------------------------------------------------------
# Préfixes des routes réservées (jamais « admin », « pro », « merchant » en clair)
# ---------------------------------------------------------------------------

_PREFIX_RE = re.compile(r"^[a-z0-9][a-z0-9-]{5,40}$")
_FORBIDDEN_WORDS = ("admin", "pro", "merchant", "staff", "ops", "back")


def _prefix(name: str, dev_default: str) -> str:
    value = env.str(name, default="").strip().strip("/").lower()
    if not value:
        if not DEBUG:
            raise ImproperlyConfigured(f"{name} est obligatoire en production.")
        return dev_default
    if not _PREFIX_RE.match(value) or any(word in value for word in _FORBIDDEN_WORDS):
        raise ImproperlyConfigured(
            f"{name} doit faire 6 à 41 caractères [a-z0-9-] et ne contenir aucun mot évident."
        )
    return value


BAKKO_MERCHANT_PREFIX = _prefix("BAKKO_MERCHANT_PREFIX", "m-local-7k2q")
BAKKO_ADMIN_PREFIX = _prefix("BAKKO_ADMIN_PREFIX", "c-local-9x4t")
if BAKKO_MERCHANT_PREFIX == BAKKO_ADMIN_PREFIX:
    raise ImproperlyConfigured("BAKKO_MERCHANT_PREFIX et BAKKO_ADMIN_PREFIX doivent différer.")

# ---------------------------------------------------------------------------
# Journaux : jamais de numéro, de code OTP ni de jeton.
# ---------------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env.str("LOG_LEVEL", default="INFO")},
    "loggers": {
        # Les erreurs 500 sont journalisées sans le corps de la requête.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}
