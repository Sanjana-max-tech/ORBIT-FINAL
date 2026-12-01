"""Fail closed before test processes acquire a database connection."""
import re

from sqlalchemy import event


SQLITE_TEST_DATABASE = "orbit_test_memory"
ISOLATED_SCHEMA = re.compile(
    r"(?:orbit_log_validation_db|orbit_(?:test|frontend_e2e|frontend_regression|lifecycle_e2e)_[0-9a-f]{10,32})\Z"
)
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def resolve_test_database(config):
    configured = config.ORBIT_TEST_DATABASE
    if config.ORBIT_ENVIRONMENT != "test":
        if configured:
            raise RuntimeError("A test database requires ORBIT_ENVIRONMENT=test.")
        return None
    if configured == "sqlite" and config.DB_NAME == SQLITE_TEST_DATABASE:
        return "sqlite"
    if (configured and configured == config.DB_NAME and ISOLATED_SCHEMA.fullmatch(configured)
            and config.DB_HOST in LOOPBACK_HOSTS):
        return "mysql"
    raise RuntimeError("Test database rejected. Configure in-memory SQLite or explicitly name an allowed isolated local MySQL schema.")


def guard_test_connection(engine, mode, expected_schema):
    if mode == "sqlite" and (engine.url.get_backend_name() != "sqlite" or engine.url.database not in (None, ":memory:")):
        raise RuntimeError("Test SQLite must be in memory.")
    if mode == "mysql" and (engine.url.get_backend_name() != "mysql" or engine.url.database != expected_schema
                            or engine.url.host not in LOOPBACK_HOSTS
                            or not ISOLATED_SCHEMA.fullmatch(expected_schema)):
        raise RuntimeError("Test MySQL engine does not match the approved isolated target.")
    if not mode:
        return

    @event.listens_for(engine, "checkout")
    def verify(dbapi_connection, _record, _proxy):
        cursor = dbapi_connection.cursor()
        try:
            if mode == "mysql":
                cursor.execute("SELECT DATABASE()")
                valid = cursor.fetchone() == (expected_schema,)
            else:
                cursor.execute("PRAGMA database_list")
                valid = all(not row[2] for row in cursor.fetchall())
        finally:
            cursor.close()
        if not valid:
            raise RuntimeError("Connected database does not match the isolated test target.")
