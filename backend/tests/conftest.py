import os
import subprocess
import sys

# must run before the app imports its settings, so everything points at the test database
os.environ["DATABASE_URL"] = "postgresql+asyncpg://retriever:retriever_dev@127.0.0.1:5432/retriever_test"
os.environ["CODE_COLLECTION"] = "code_chunks_test"

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def migrate():
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)


@pytest_asyncio.fixture
async def db():
    async with SessionLocal() as s:
        await s.execute(text("TRUNCATE jobs, repos CASCADE"))
        await s.commit()
    yield
    await engine.dispose()  # each test has its own event loop, so drop pooled connections between tests


@pytest_asyncio.fixture
async def client(db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
