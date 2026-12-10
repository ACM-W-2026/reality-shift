from alembic import context
from sqlalchemy import text

from app.core.db import build_engine
from app.core.settings import Settings
from app.models import Event

settings = Settings()
if settings.sqlalchemy_url is None:
    raise RuntimeError("DATABASE_URL is required for migrations")

if context.is_offline_mode():
    context.configure(
        url=settings.sqlalchemy_url, target_metadata=Event.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(settings, migration=True)
    try:
        with engine.begin() as connection:
            # Serialize deploy and operator runs against the same database.
            connection.execute(text("SELECT pg_advisory_xact_lock(626615760375358172)"))
            context.configure(connection=connection, target_metadata=Event.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
