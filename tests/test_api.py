from datetime import timedelta

from backend.database import SessionLocal
from backend.models import Machine, Queue
from backend.services.machine_service import now_utc


def test_machine_list_starts_idle(client):
    response = client.get("/api/machines")
    assert response.status_code == 200
    assert len(response.json()) == 3
    assert all(machine["status"] == "idle" for machine in response.json())


def test_start_validates_duration_and_persists_running_state(client):
    invalid = client.post("/api/machines/washer1/start", json={"bed_no": "101-1", "duration_minutes": 60})
    assert invalid.status_code == 422
    started = client.post("/api/machines/washer1/start", json={"bed_no": "101-1", "duration_minutes": 40})
    assert started.status_code == 201
    assert started.json()["operation_token"]
    machine = next(row for row in client.get("/api/machines").json() if row["machine_id"] == "washer1")
    assert machine["status"] == "running"
    assert machine["current_bed"] == "101-1"


def test_queue_order_and_reservation_first_user_must_start(client):
    first = client.post("/api/queues", json={"machine_id": "washer1", "bed_no": "201-1"}).json()
    second = client.post("/api/queues", json={"machine_id": "washer1", "bed_no": "202-1"}).json()
    assert first["position"] == 1
    assert second["position"] == 2
    rejected = client.post("/api/machines/washer1/start", json={"bed_no": "202-1", "duration_minutes": 30})
    assert rejected.status_code == 409
    started = client.post("/api/machines/washer1/start", json={"bed_no": "201-1", "duration_minutes": 30})
    assert started.status_code == 201
    with SessionLocal() as db:
        assert db.get(Queue, first["queue_id"]).status == "completed"


def test_queue_cancellation_requires_the_token_for_that_exact_queue(client):
    first = client.post("/api/queues", json={"machine_id": "washer1", "bed_no": "401-1"}).json()
    second = client.post("/api/queues", json={"machine_id": "washer1", "bed_no": "402-1"}).json()

    missing_token = client.delete(f"/api/queues/{first['queue_id']}")
    another_queue_token = client.delete(
        f"/api/queues/{first['queue_id']}",
        headers={"X-Operation-Token": second["operation_token"]},
    )
    assert missing_token.status_code == 403
    assert another_queue_token.status_code == 403

    active = client.get("/api/machines/washer1/queues").json()
    assert [row["queue_id"] for row in active] == [first["queue_id"], second["queue_id"]]

    owner_cancel = client.delete(
        f"/api/queues/{first['queue_id']}",
        headers={"X-Operation-Token": first["operation_token"]},
    )
    assert owner_cancel.status_code == 200
    active = client.get("/api/machines/washer1/queues").json()
    assert [row["queue_id"] for row in active] == [second["queue_id"]]


def test_release_requires_operation_token_and_writes_pickup_history(client):
    result = client.post("/api/machines/washer1/start", json={"bed_no": "301-1", "duration_minutes": 30}).json()
    with SessionLocal() as db:
        machine = db.get(Machine, "washer1")
        machine.end_time = now_utc() - timedelta(seconds=1)
        db.commit()
    client.get("/api/machines")
    denied = client.post("/api/machines/washer1/release", headers={"X-Operation-Token": "wrong"})
    assert denied.status_code == 403
    released = client.post("/api/machines/washer1/release", headers={"X-Operation-Token": result["operation_token"]})
    assert released.status_code == 200
    history = client.get("/api/machines/history").json()
    assert len(history) == 1
    assert history[0]["pickup_time"] is not None
