import os
import re
from pathlib import Path

import dj_database_url
import environ
from django.core.exceptions import ImproperlyConfigured
from django.test.runner import DiscoverRunner

environ.Env.read_env(Path(__file__).resolve().parent.parent / ".env")
local_database_url = environ.Env()("LOCAL_DATABASE_URL", default="")
test_database_name = os.environ.get("MYCELIUM_TEST_DB_NAME", "")

if not local_database_url:
    raise ImproperlyConfigured("LOCAL_DATABASE_URL is required for MySQL tests.")
if not re.fullmatch(r"[A-Za-z0-9_]+_test", test_database_name):
    raise ImproperlyConfigured(
        "Set MYCELIUM_TEST_DB_NAME to a dedicated database name ending in _test."
    )

database = dj_database_url.parse(local_database_url)
if database["ENGINE"] != "django.db.backends.mysql":
    raise ImproperlyConfigured("LOCAL_DATABASE_URL must point to a MySQL server.")
if database["NAME"] == test_database_name:
    raise ImproperlyConfigured("The test database must differ from the local application database.")

from .test_settings import *  # noqa: F403
from .database import enable_mysql_strict_mode

database["NAME"] = test_database_name
database["TEST"] = {"NAME": test_database_name}
enable_mysql_strict_mode(database)
DATABASES = {"default": database}
MIGRATION_MODULES = {}


class ReuseTestDatabaseRunner(DiscoverRunner):
    def __init__(self, *args, **kwargs):
        kwargs["keepdb"] = True
        super().__init__(*args, **kwargs)


TEST_RUNNER = "config.mysql_test_settings.ReuseTestDatabaseRunner"
