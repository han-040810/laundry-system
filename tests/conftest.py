import os

import pytest
from sqlalchemy.engine import make_url

# These fixtures delete rows. Require an explicitly named, dedicated PostgreSQL database.
test_url = os.environ.get("TEST_DATABASE_URL")
if not test_url:
    raise pytest.UsageError("Set TEST_DATABASE_URL to a dedicated PostgreSQL database ending in _test.")
url = make_url(test_url)
if url.get_backend_name() != "postgresql" or not (url.database or "").endswith("_test"):
    raise pytest.UsageError("TEST_DATABASE_URL must point to a PostgreSQL database ending in _test.")
os.environ["DATABASE_URL"] = test_url

from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.database import Base, SessionLocal, engine
from backend.main import app
from backend.models import Machine, OperationEvent, Queue, UsageRecord


@pytest.fixture
def client():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.execute(delete(OperationEvent))
        db.execute(delete(UsageRecord))
        db.execute(delete(Queue))
        db.execute(delete(Machine))
        db.add_all([
            Machine(machine_id="washer1", machine_name="洗衣機 1", machine_type="washer", status="idle"),
            Machine(machine_id="washer2", machine_name="洗衣機 2", machine_type="washer", status="idle"),
            Machine(machine_id="dryer1", machine_name="烘乾機 1", machine_type="dryer", status="idle"),
        ])
        db.commit()
    with TestClient(app) as test_client:
        yield test_client
    with SessionLocal() as db:
        db.execute(delete(OperationEvent))
        db.execute(delete(UsageRecord))
        db.execute(delete(Queue))
        db.execute(delete(Machine))
        db.commit()
