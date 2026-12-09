"""Django settings for the Team Project Planner.

The tool persists to local JSON files (see ``implementations/storage.py``), so no
Django database, auth, session or admin apps are configured.
"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "dev-only-key-not-for-production-use"
DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

INSTALLED_APPS = [
    "django.contrib.staticfiles",  # serves the browsable API's CSS/JS under runserver
    "rest_framework",
    "api",
]

MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,  # needed for the browsable API templates
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# No relational database is used; persistence is file based (db/ folder).
DATABASES = {}

# Where the JSON persistence files and exported board reports live.
PLANNER_DB_DIR = BASE_DIR / "db"
PLANNER_OUT_DIR = BASE_DIR / "out"

STATIC_URL = "static/"

# Django REST Framework is used only for its request/response handling and the Browsable API.
# JSON stays the default representation (browsers asking for HTML get the browsable page).
# No auth/permissions: the assignment has no users-as-accounts concept.
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "api.http.exception_handler",
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
