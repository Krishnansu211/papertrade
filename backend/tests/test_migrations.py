import os
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from app.models import Base

ROOT = os.path.dirname(os.path.dirname(__file__))


def _cfg():
    c = Config(os.path.join(ROOT, "alembic.ini")); c.set_main_option("script_location", os.path.join(ROOT, "migrations")); return c


def test_migration_matches_models(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path/'m.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(_cfg(), "head")
    tables = set(inspect(create_engine(url)).get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)


def test_downgrade_removes_everything(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path/'m.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(_cfg(), "head"); command.downgrade(_cfg(), "base")
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}
