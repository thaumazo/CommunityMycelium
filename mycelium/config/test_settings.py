import os

os.environ["RUN_MODE"] = "local"
os.environ["LOCAL_DATABASE_URL"] = "sqlite:///:memory:"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-only-secret-key-not-for-production"
os.environ["URL_OVERRIDE"] = "example.com"
os.environ["REGISTRATION_MODE"] = "open"

from .settings import *  # noqa: F403

INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "apps.megachart"]  # noqa: F405
MIGRATION_MODULES = {
    app.rsplit(".", 1)[-1]: None for app in INSTALLED_APPS if app.startswith("apps.")
}
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "TEST": {"NAME": ":memory:"},
    }
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
