from django.core.exceptions import ImproperlyConfigured


MYSQL_STRICT_MODE_COMMAND = (
    "SET SESSION sql_mode = IF("
    "FIND_IN_SET('STRICT_ALL_TABLES', @@SESSION.sql_mode) OR "
    "FIND_IN_SET('STRICT_TRANS_TABLES', @@SESSION.sql_mode), "
    "@@SESSION.sql_mode, "
    "CONCAT_WS(',', NULLIF(@@SESSION.sql_mode, ''), 'STRICT_TRANS_TABLES'))"
)


def enable_mysql_strict_mode(database):
    if database["ENGINE"] != "django.db.backends.mysql":
        return
    options = database.setdefault("OPTIONS", {})
    if "init_command" in options:
        raise ImproperlyConfigured(
            "MySQL init_command cannot be combined with the required strict-mode "
            "initialization. Remove it from the database URL."
        )
    options["init_command"] = MYSQL_STRICT_MODE_COMMAND
