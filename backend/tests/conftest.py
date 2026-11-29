"""Test setup: a dedicated database (pins_test), a temp media folder, and API clients.

Run with:  docker compose run --rm test
"""

import os
import tempfile

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

os.environ.setdefault("APP_ENV", "test")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["MEDIA_ROOT"] = tempfile.mkdtemp(prefix="pin-media-")
os.environ.setdefault("PUBLIC_ORIGIN", "http://localhost:5173")

HEADERS = {"X-Requested-With": "pin-collector"}
EMAIL = "collector@example.com"
PASSWORD = "correct horse battery"


def _ensure_database() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def database():
    _ensure_database()
    import app.models  # noqa: F401  (register tables)
    from app.db.base import Base
    from app.db.session import get_engine

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def clean(database):
    yield
    from app.core.security import login_limiter
    from app.db.base import Base

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with database.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    login_limiter._failures.clear()


@pytest.fixture
def db(database):
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def user(db):
    from app.core.security import hash_password
    from app.models import User

    u = User(email=EMAIL, password_hash=hash_password(PASSWORD))
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def anon():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app, headers=HEADERS) as c:
        yield c


@pytest.fixture
def client(anon, user):
    r = anon.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert r.status_code == 204, r.text
    return anon


# ---------- small factories ----------

@pytest.fixture
def make(client):
    class Make:
        def _post(self, path, **body):
            r = client.post(path, json=body)
            assert r.status_code == 201, r.text
            return r.json()

        def category(self, name="Animals"):
            return self._post("/api/categories", name=name)

        def theme(self, name="Foxes"):
            return self._post("/api/themes", name=name)

        def artist(self, name="Mika Studio"):
            return self._post("/api/artists", name=name)

        def location(self, name="Expo Center", city="Portland", country="United States"):
            return self._post("/api/locations", name=name, city=city, country=country)

        def event(self, name="Fan Expo 2023", location_id=None, start_date=None):
            return self._post("/api/events", name=name, location_id=location_id, start_date=start_date)

        def display(self, name="Blue banner", type="banner"):
            return self._post("/api/displays", name=name, type=type)

        def pin(self, name="Moon Rabbit", **fields):
            return self._post("/api/pins", name=name, **fields)

    return Make()


def jpeg_bytes(size=(800, 600), color=(200, 80, 80)) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()
