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
        pool_timeout=2,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=1500"},
    )
