import sys

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.isolation import guard_test_connection, resolve_test_database


TEST_DATABASE_MODE = resolve_test_database(settings)
if not TEST_DATABASE_MODE and (
    "pytest" in sys.modules or getattr(sys.modules.get("__main__"), "__package__", None) == "unittest"
):
    raise RuntimeError("The test process imported the application before an isolated database was configured.")


# Database connection URL
DATABASE_URL = URL.create("sqlite") if TEST_DATABASE_MODE == "sqlite" else URL.create(
    drivername="mysql+pymysql",
    username=settings.DB_USER,
    password=settings.DB_PASSWORD,
    host=settings.DB_HOST,
    port=settings.DB_PORT,
    database=settings.DB_NAME
)


# Database engine
engine = (create_engine(DATABASE_URL, poolclass=StaticPool, connect_args={"check_same_thread": False})
          if TEST_DATABASE_MODE == "sqlite" else
          create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=3600))
guard_test_connection(engine, TEST_DATABASE_MODE, settings.DB_NAME)


def verify_test_database():
    if TEST_DATABASE_MODE:
        with engine.connect():
            pass


# Database session
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False
)

# Register ORM hooks in both API and worker processes.
from app.services import trace_context as _trace_context  # noqa: E402,F401


# Base class for database models
class Base(DeclarativeBase):
    pass


# Database dependency
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
