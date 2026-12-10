from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.settings import Settings


class Base(DeclarativeBase):
    pass


def build_engine(settings: Settings, *, migration: bool = False):
    url = settings.sqlalchemy_url
    if url is None:
        return None
    statement_timeout = 120_000 if migration else 1500
    idle_timeout = 120_000 if migration else 5000
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_recycle=300,
        connect_args={
            "connect_timeout": 2,
            **({"gssencmode": "disable"} if settings.protected_runtime else {}),
            "options": (
                f"-c timezone=UTC -c statement_timeout={statement_timeout} "
                f"-c idle_in_transaction_session_timeout={idle_timeout}"
            ),
        },
    )
