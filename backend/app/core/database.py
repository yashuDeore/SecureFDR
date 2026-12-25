from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# pg8000 is pure Python. Windows Smart App Control blocks psycopg's bundled DLL.
engine = create_engine(
    settings.database_url,
    pool_size=10,
    max_overflow=10,
    pool_pre_ping=True,
    hide_parameters=True,  # keep bound values out of logs and tracebacks
    connect_args=settings.database_options,
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _session_settings(connection, _record) -> None:
    cursor = connection.cursor()
    cursor.execute("SET TIME ZONE 'UTC'")
    cursor.execute("SET statement_timeout = '15s'")
    cursor.close()
    connection.commit()


def get_db() -> Iterator[Session]:
    """One session per request. Handlers commit explicitly; anything else rolls back."""
    with SessionLocal() as db:
        yield db
