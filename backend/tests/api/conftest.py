"""
In-process integration test fixtures.

Isolation strategy: every test runs inside an uncommitted connection.
Session.commit() creates savepoints instead of real commits, so a single
conn.rollback() at teardown undoes everything the test wrote.

The WCS lifespan (seed_stations) is patched to a no-op so tests can run
without a live Redis instance.
"""
from __future__ import annotations

import os
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# Patch seed_stations before the app module is imported so the lifespan
# never touches Redis during tests.
import app.systems.wcs.service as _wcs_service  # noqa: E402 — must be early
_wcs_service.seed_stations = AsyncMock()  # type: ignore[assignment]

from app.core.db import Base, get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
# app.main imports all routers which import all models, so Base.metadata is
# fully populated after this import — no further model imports needed.

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://openwm:openwm_dev@localhost:5432/openwm",
)

_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, future=True)


@pytest.fixture(scope="session", autouse=True)
def setup_schema():
    """Ensure all tables exist once per test session (idempotent)."""
    Base.metadata.create_all(_engine)


@pytest.fixture
def connection():
    with _engine.connect() as conn:
        conn.begin()
        yield conn
        conn.rollback()


@pytest.fixture
def db_session(connection):
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()


@pytest.fixture(autouse=True)
def wire_factories(db_session):
    from tests.api.factories import set_session
    set_session(db_session)


@pytest.fixture
def override_db(db_session):
    def _get_db_override():
        yield db_session

    fastapi_app.dependency_overrides[get_db] = _get_db_override
    yield
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
async def client(override_db):
    async with AsyncClient(
        transport=ASGITransport(app=fastapi_app),
        base_url="http://test",
    ) as c:
        yield c
