import sys
import os
from tempfile import mkdtemp
import pytest

sys.path.insert(0, os.path.dirname(__file__))


def pytest_configure():
    # Before collection imports the application, replace the implicit .env DB
    # with a process-local target. Explicit overrides still undergo validation.
    if os.environ.get("ORBIT_ENVIRONMENT", "test") != "test":
        raise pytest.UsageError("Backend tests require ORBIT_ENVIRONMENT=test.")
    os.environ["ORBIT_ENVIRONMENT"] = "test"
    os.environ["ORBIT_LANGFUSE_ENABLED"] = "false"
    if "ORBIT_WORKSPACE_ROOT" not in os.environ:
        os.environ["ORBIT_WORKSPACE_ROOT"] = mkdtemp(prefix="orbit-pytest-workspaces-")
    os.environ.setdefault("ORBIT_RUNNABLE_PROJECTS_JSON", "{}")
    os.environ.setdefault("ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON", "{}")
    if "ORBIT_MYSQL_CONCURRENCY_DB" in os.environ and (
        os.environ.get("ORBIT_TEST_DATABASE") != os.environ["ORBIT_MYSQL_CONCURRENCY_DB"]
        or not os.environ.get("ORBIT_TEST_DATABASE")
    ):
        raise pytest.UsageError("Configure the same isolated MySQL schema as ORBIT_TEST_DATABASE and ORBIT_MYSQL_CONCURRENCY_DB.")
    os.environ.setdefault("ORBIT_TEST_DATABASE", "sqlite")
    if os.environ["ORBIT_TEST_DATABASE"] == "sqlite":
        os.environ.setdefault("DB_NAME", "orbit_test_memory")


def pytest_sessionstart(session):
    try:
        from app.database.session import TEST_DATABASE_MODE, engine, verify_test_database
        if TEST_DATABASE_MODE is None:
            raise RuntimeError("Pytest did not initialize an isolated database engine.")
        verify_test_database()
        if TEST_DATABASE_MODE == "mysql":
            from sqlalchemy import text
            # MySQL integration runs may coordinate multiple sessions, but only
            # one pytest process may own the integration schema at a time.
            connection = engine.connect()
            try:
                from hashlib import sha256
                name = "orbit:pytest:" + sha256(engine.url.database.encode()).hexdigest()[:48]
                if connection.scalar(text("SELECT GET_LOCK(:name, 0)"), {"name": name}) != 1:
                    raise RuntimeError("The isolated MySQL schema is already in use by another pytest process.")
            except BaseException:
                connection.close()
                raise
            def release_lock():
                try:
                    connection.invalidate()
                finally:
                    connection.close()
            session.config.add_cleanup(release_lock)
    except Exception as exc:
        raise pytest.UsageError(f"Cannot start isolated backend tests ({type(exc).__name__}): "
                                f"{exc if isinstance(exc, RuntimeError) else 'database verification failed'}") from None
