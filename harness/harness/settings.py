"""Django settings for the Power BI scale-test harness."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-secret-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "runner",
]

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "harness.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    },
]

WSGI_APPLICATION = "harness.wsgi.application"

# SQLite holds run history. Kept on a mounted volume so history survives restarts.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("HARNESS_DB", str(BASE_DIR / "data" / "harness.sqlite3")),
        "OPTIONS": {"timeout": 30},
    }
}

STATIC_URL = "static/"
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ── Endpoints the harness talks to (DNS names on the saas-protect network) ──
CONTROLPLANE_URL = os.environ.get("CONTROLPLANE_URL", "http://controlplane:8080")
POLYMORPH_URL = os.environ.get("POLYMORPH_URL", "http://polymorph:8090")
CLICKHOUSE_URL = os.environ.get("CLICKHOUSE_URL", "http://clickhouse:8123")
CLICKHOUSE_DB = os.environ.get("CLICKHOUSE_DATABASE", "veeam_saas_protect")
CLICKHOUSE_USER = os.environ.get("CLICKHOUSE_USERNAME", "myuser")
CLICKHOUSE_PASSWORD = os.environ.get("CLICKHOUSE_PASSWORD", "mypassword")
LOCALSTACK_URL = os.environ.get("LOCALSTACK_URL", "http://localstack:4566")

# Path to the stub config file (mounted into the container).
STUB_CONFIG_PATH = os.environ.get("STUB_CONFIG_PATH", "/config/stub.yaml")
