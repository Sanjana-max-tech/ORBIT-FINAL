from alembic import context
from sqlalchemy import engine_from_config, pool
from app.core.config import settings
from app.database.session import Base, DATABASE_URL
from app.database.session import TEST_DATABASE_MODE
from app.database.isolation import guard_test_connection
from app import models  # noqa: F401

config = context.config
# Alembic needs the actual configured secret for online connections. Escape
# percent signs for ConfigParser interpolation; never log or print this URL.
online_url = DATABASE_URL.render_as_string(hide_password=False).replace("%", "%%")
config.set_main_option("sqlalchemy.url", online_url)
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(url=DATABASE_URL.render_as_string(hide_password=True), target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    if not TEST_DATABASE_MODE:
        raise RuntimeError(
            "Online Alembic migrations require ORBIT_ENVIRONMENT=test and an approved isolated database."
        )
    connectable = engine_from_config(config.get_section(config.config_ini_section), prefix="sqlalchemy.", poolclass=pool.NullPool)
    guard_test_connection(connectable, TEST_DATABASE_MODE, DATABASE_URL.database)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
