import os
from alembic import context
from sqlalchemy import create_engine
from app.core.config import settings
from app.models import Base

config = context.config
target_metadata = Base.metadata
URL = os.environ.get("DATABASE_URL") or settings.DATABASE_URL


def run_migrations_offline():
    context.configure(url=URL, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    engine = create_engine(URL)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_offline() if context.is_offline_mode() else run_migrations_online()
