import os
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["BCRYPT_ROUNDS"] = "4"
import pytest
from sqlalchemy.orm import sessionmaker
from app.core.db import make_engine
from app.models import Base, User, Instrument
from app.models.enums import InstrumentType


@pytest.fixture()
def db():
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


@pytest.fixture()
def user(db):
    u = User(email="a@b.com", password_hash="x"); db.add(u); db.commit(); return u


@pytest.fixture()
def stock(db):
    i = Instrument(symbol="TCS", name="TCS", type=InstrumentType.STOCK); db.add(i); db.commit(); return i


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.db import get_db
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with Session() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    c = TestClient(app)
    c.Session = Session
    yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def authed(client):
    """A registered user: returns (client, auth headers)."""
    r = client.post("/api/v1/auth/register", json={"full_name": "Test User", "email": "t@example.com", "password": "secret123"})
    return client, {"Authorization": f"Bearer {r.json()['access_token']}"}

@pytest.fixture()
def seeded(client):
    from app.seed.run import run_all
    with client.Session() as s:
        run_all(s)
    return client