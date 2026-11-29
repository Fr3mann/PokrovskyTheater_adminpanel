import os
import tempfile
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-only-secret-key")
os.environ.setdefault("POSTGRES_DB", "test")
os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("POSTGRES_PORT", "5432")

from config.settings import *  # noqa: E402, F403

DEBUG = False
ALLOWED_HOSTS = ["testserver"]
BOT_TOKEN = "test-only-bot-token"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

_TEST_MEDIA_DIRECTORY = tempfile.TemporaryDirectory(prefix="pokrovsky-theater-test-media-")
_TEST_STATIC_DIRECTORY = tempfile.TemporaryDirectory(prefix="pokrovsky-theater-test-static-")
MEDIA_ROOT = Path(_TEST_MEDIA_DIRECTORY.name)
STATIC_ROOT = Path(_TEST_STATIC_DIRECTORY.name)
