from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.settings import Settings


class Base(DeclarativeBase):
    pass


def build_engine(settings: Settings):
    url = settings.sqlalchemy_url
    if url is None:
        return None
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        pool_timeout=2,
        connect_args={
            "connect_timeout": 2,
            "options": "-c timezone=UTC -c statement_timeout=1500 -c idle_in_transaction_session_timeout=5000",
        },
    )
