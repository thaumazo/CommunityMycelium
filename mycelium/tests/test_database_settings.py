from unittest import skipUnless

from django.core.exceptions import ImproperlyConfigured
from django.db import DataError, connection, transaction
from django.test import SimpleTestCase, TestCase

from apps.commons.models import Commons
from config.database import MYSQL_STRICT_MODE_COMMAND, enable_mysql_strict_mode


class DatabaseConfigurationTests(SimpleTestCase):
    def test_existing_init_command_is_not_overwritten(self):
        database = {
            "ENGINE": "django.db.backends.mysql",
            "OPTIONS": {"init_command": "SET @existing = 1"},
        }
        with self.assertRaises(ImproperlyConfigured):
            enable_mysql_strict_mode(database)
        self.assertEqual(database["OPTIONS"]["init_command"], "SET @existing = 1")

    def test_non_mysql_settings_are_unchanged(self):
        database = {"ENGINE": "django.db.backends.sqlite3"}
        enable_mysql_strict_mode(database)
        self.assertEqual(database, {"ENGINE": "django.db.backends.sqlite3"})


@skipUnless(connection.vendor == "mysql", "Requires MySQL or MariaDB")
class MySQLStrictModeTests(TestCase):
    def test_connection_rejects_truncated_values(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@SESSION.sql_mode")
            modes = set(cursor.fetchone()[0].split(","))
        self.assertTrue({"STRICT_TRANS_TABLES", "STRICT_ALL_TABLES"} & modes)
        with self.assertRaises(DataError), transaction.atomic():
            Commons.objects.create(title="x" * 256)

    def test_initialization_preserves_other_modes(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@SESSION.sql_mode")
            original = cursor.fetchone()[0]
            try:
                cursor.execute("SET SESSION sql_mode = %s", [""])
                cursor.execute(MYSQL_STRICT_MODE_COMMAND)
                cursor.execute("SELECT @@SESSION.sql_mode")
                self.assertEqual(cursor.fetchone()[0], "STRICT_TRANS_TABLES")
                cursor.execute("SET SESSION sql_mode = %s", ["NO_ZERO_DATE"])
                cursor.execute(MYSQL_STRICT_MODE_COMMAND)
                cursor.execute("SELECT @@SESSION.sql_mode")
                self.assertEqual(
                    set(cursor.fetchone()[0].split(",")),
                    {"NO_ZERO_DATE", "STRICT_TRANS_TABLES"},
                )
                cursor.execute("SET SESSION sql_mode = %s", ["STRICT_ALL_TABLES,NO_ZERO_DATE"])
                cursor.execute(MYSQL_STRICT_MODE_COMMAND)
                cursor.execute("SELECT @@SESSION.sql_mode")
                self.assertEqual(
                    set(cursor.fetchone()[0].split(",")),
                    {"NO_ZERO_DATE", "STRICT_ALL_TABLES"},
                )
            finally:
                cursor.execute("SET SESSION sql_mode = %s", [original])
