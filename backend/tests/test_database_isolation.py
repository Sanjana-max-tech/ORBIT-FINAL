import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.isolation import guard_test_connection, resolve_test_database


@pytest.mark.parametrize(("configured", "resolved", "host"), [
    (None, "orbit_db", "localhost"),
    ("sqlite", "orbit_db", "localhost"),
    ("orbit_db", "orbit_db", "localhost"),
    ("orbit", "orbit", "localhost"),
    ("orbit_test_db", "orbit_db", "localhost"),
    ("orbit_test_db", "orbit_test_db", "db.example.test"),
    ("orbit_test_db", "orbit_test_db_backup", "localhost"),
])
def test_rejects_unsafe_database_configuration(configured, resolved, host):
    config = Settings(_env_file=None, ORBIT_ENVIRONMENT="test", ORBIT_TEST_DATABASE=configured,
                      DB_NAME=resolved, DB_HOST=host)
    with pytest.raises(RuntimeError, match="Test database rejected"):
        resolve_test_database(config)


def test_allows_only_the_explicit_log_validation_schema_for_this_run():
    config = Settings(_env_file=None, ORBIT_ENVIRONMENT="test",
                      ORBIT_TEST_DATABASE="orbit_log_validation_db",
                      DB_NAME="orbit_log_validation_db", DB_HOST="localhost")
    assert resolve_test_database(config) == "mysql"


@pytest.mark.parametrize("schema", [
    "orbit_db",
    "orbit_fresh_test_db",
    "orbit_test_db",
    "production",
    "production_orbit",
])
def test_rejects_protected_or_production_schema_names(schema):
    config = Settings(_env_file=None, ORBIT_ENVIRONMENT="test", ORBIT_TEST_DATABASE=schema,
                      DB_NAME=schema, DB_HOST="localhost")
    with pytest.raises(RuntimeError, match="Test database rejected"):
        resolve_test_database(config)


def test_session_url_resolves_to_explicit_log_validation_schema():
    run = subprocess.run(
        [sys.executable, "-c", "from app.database.session import DATABASE_URL; print(DATABASE_URL.database)"],
        capture_output=True, text=True,
        env={**os.environ, "ORBIT_ENVIRONMENT": "test",
             "ORBIT_TEST_DATABASE": "orbit_log_validation_db",
             "DB_NAME": "orbit_log_validation_db", "DB_HOST": "localhost"}, timeout=30)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "orbit_log_validation_db"


def test_development_configuration_defaults_to_existing_database():
    config = Settings(_env_file=None, ORBIT_ENVIRONMENT="development", ORBIT_TEST_DATABASE=None,
                      DB_NAME="orbit")
    assert config.ORBIT_ENVIRONMENT == "development"
    assert config.ORBIT_TEST_DATABASE is None
    assert config.DB_NAME == "orbit"
    assert resolve_test_database(config) is None


def test_test_process_refuses_shared_schema_before_application_startup():
    run = subprocess.run([sys.executable, "-c", "import app.database.session"], capture_output=True, text=True,
                         env={**os.environ, "ORBIT_ENVIRONMENT": "test", "DB_NAME": "orbit_db",
                              "ORBIT_TEST_DATABASE": "orbit_db"}, timeout=30)
    assert run.returncode != 0
    assert "Test database rejected" in run.stderr


def test_online_alembic_refuses_to_run_without_isolated_test_mode():
    env = {**os.environ, "ORBIT_ENVIRONMENT": "development", "DB_NAME": "orbit"}
    env.pop("ORBIT_TEST_DATABASE", None)
    run = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "0020_log_trace_and_incidents"],
        capture_output=True, text=True, env=env, timeout=30)
    assert run.returncode != 0
    assert "Online Alembic migrations require" in run.stderr


def test_guard_verifies_the_connected_sqlite_target_before_reuse(tmp_path):
    engine = create_engine("sqlite://", poolclass=StaticPool)
    guard_test_connection(engine, "sqlite", "orbit_test_memory")
    try:
        with engine.connect() as db:
            assert db.exec_driver_sql("SELECT 1").scalar() == 1
            db.exec_driver_sql("ATTACH DATABASE ? AS file_backed", (str(tmp_path / "file.sqlite"),))
        with pytest.raises(RuntimeError, match="does not match the isolated test target"):
            engine.connect()
    finally:
        engine.dispose()
