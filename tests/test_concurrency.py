"""Concurrent API requests against PostgreSQL, with independent DB sessions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.database import SessionLocal
from backend.main import app
from backend.models import Machine, OperationEvent, UsageRecord


@pytest.mark.parametrize("round_number", range(3))
def test_only_one_simultaneous_start_succeeds(client, round_number):
    # The client fixture initializes an isolated database and idle machines.
    # Each worker has its own HTTP client; each request gets its own DB session.
    workers = 8
    gate = Barrier(workers, timeout=30)

    def start_at_once(index):
        worker_client = TestClient(app)
        try:
            gate.wait()
            response = worker_client.post(
                "/api/machines/washer1/start",
                json={"bed_no": f"{100 + index}-1", "duration_minutes": 40},
            )
            return response.status_code
        finally:
            worker_client.close()

    with ThreadPoolExecutor(max_workers=workers) as executor:
        statuses = list(executor.map(start_at_once, range(workers)))

    print(f"round {round_number + 1}: {statuses}")
    assert statuses.count(201) == 1
    assert statuses.count(409) == workers - 1
    with SessionLocal() as db:
        machine = db.get(Machine, "washer1")
        assert machine.status == "running"
        records = db.scalar(
            select(func.count()).select_from(UsageRecord).where(
                UsageRecord.machine_id == "washer1"
            )
        )
        started_events = db.scalar(
            select(func.count()).select_from(OperationEvent).where(
                OperationEvent.machine_id == "washer1",
                OperationEvent.event_type == "started",
            )
        )
        assert records == 1
        assert started_events == 1
