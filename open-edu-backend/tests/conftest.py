import os
import tempfile
import threading
from pathlib import Path

from fakeredis import TcpFakeServer

ADMIN_KEY = "test-only-admin-key-0123456789"
_tmp = tempfile.mkdtemp(prefix="learning-aid-test-")


def _local_redis() -> str:
    """A stand-in for Redis, so that local tests use the cache in the same way as CI."""
    server = TcpFakeServer(("127.0.0.1", 0), server_type="redis")
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"redis://127.0.0.1:{server.server_address[1]}/0"


os.environ.update(
    ENVIRONMENT="test",
    # CI sets the TEST_ variables to run the same tests on the production services.
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", f"sqlite:///{Path(_tmp).as_posix()}/test.db"),
    REDIS_URL=os.environ.get("TEST_REDIS_URL") or _local_redis(),
    VECTOR_DB_TYPE=os.environ.get("TEST_VECTOR_DB_TYPE", "faiss"),
    ADMIN_API_KEY=ADMIN_KEY,
    CORS_ORIGINS='["http://localhost:3000"]',
    RATE_LIMIT_PER_MINUTE="100000",
    ANALYZE_RATE_LIMIT_PER_MINUTE="1000",
    MAX_FILE_SIZE_MB="1",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def client():
    """The real app with the real models and a temporary database."""
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    from app.main import app

    with TestClient(app) as test_client:
        test_client.portal.call(_seed)
        yield test_client


async def _seed():
    from app.core.database import SessionLocal
    from app.services.harvester.base import HarvestedResource
    from app.services.indexer import save_resource

    rows = [
        ("Photosynthesis", "article", "CC-BY-SA-4.0", "Wikipedia",
         "Plants turn sunlight, water and carbon dioxide into sugar inside chloroplasts."),
        ("Neural Networks", "video", "CC-BY-4.0", "OpenStax",
         "Layers of artificial neurons learn patterns from data by adjusting weights."),
        ("The French Revolution", "document", "CC0-1.0", "arXiv",
         "In 1789 the people of Paris stormed the Bastille and ended the old monarchy."),
    ]  # fmt: skip
    async with SessionLocal() as db:
        for title, kind, license_type, platform, text in rows:
            await save_resource(
                db,
                HarvestedResource(
                    title=title,
                    type=kind,
                    url=f"https://example.org/{title.replace(' ', '-')}",
                    description=text,
                    text=text,
                    license_type=license_type,
                    license_url=None,
                    source_platform=platform,
                ),
            )


@pytest.fixture
def admin():
    return {"X-Admin-API-Key": ADMIN_KEY}


@pytest.fixture
def speech():
    return (FIXTURES / "speech.flac").read_bytes()


@pytest.fixture
def speech_words():
    return set((FIXTURES / "speech.txt").read_text(encoding="utf-8").lower().split())
