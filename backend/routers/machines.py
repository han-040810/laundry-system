from datetime import timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Machine, OperationEvent, Queue, UsageRecord
from ..schemas import StartRequest
from ..services.machine_service import fast_forward, machine_lock, now_utc, release_machine, start_machine, sync_machine, waiting

router = APIRouter(prefix="/api/machines", tags=["machines"])


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value else None


def machine_json(db: Session, machine: Machine, now):
    queue = waiting(db, machine.machine_id)
    return {
        "machine_id": machine.machine_id,
        "machine_name": machine.machine_name,
        "machine_type": machine.machine_type,
        "status": machine.status,
        "current_bed": machine.current_bed,
        "start_time": as_utc(machine.start_time),
        "end_time": as_utc(machine.end_time),
        "pickup_started_at": as_utc(machine.pickup_started_at),
        "reservation_deadline": as_utc(machine.reservation_deadline),
        "remaining_seconds": max(0, int((machine.end_time - now).total_seconds())) if machine.status == "running" and machine.end_time else 0,
        "pickup_elapsed_seconds": max(0, int((now - machine.pickup_started_at).total_seconds())) if machine.status == "pickup" and machine.pickup_started_at else 0,
        "queue": [{"queue_id": q.queue_id, "bed_no": q.bed_no, "queue_time": as_utc(q.queue_time)} for q in queue],
    }


@router.get("")
def list_machines(db: Session = Depends(get_db)):
    now = now_utc()
    try:
        rows = list(db.scalars(select(Machine).order_by(Machine.machine_id)))
        # Lock one machine at a time so simultaneous starts, polling and expiry stay serialized.
        for row in rows:
            locked = machine_lock(db, row.machine_id)
            sync_machine(db, locked, now)
        db.commit()
        rows = list(db.scalars(select(Machine).order_by(Machine.machine_id)))
        return [machine_json(db, row, now) for row in rows]
    except Exception:
        db.rollback()
        raise


@router.post("/{machine_id}/start", status_code=201)
def start(machine_id: str, body: StartRequest, db: Session = Depends(get_db)):
    token = start_machine(db, machine_id, body.bed_no.upper(), body.duration_minutes)
    return {"message": "已開始使用", "operation_token": token}


@router.post("/{machine_id}/release")
def release(machine_id: str, x_operation_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    release_machine(db, machine_id, x_operation_token)
    return {"message": "機器已釋出"}


@router.post("/{machine_id}/fast-forward")
def fast_forward_endpoint(machine_id: str, x_operation_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    fast_forward(db, machine_id, x_operation_token)
    return {"message": "已將結束時間提前至 3 秒後"}


@router.get("/{machine_id}/queues")
def machine_queues(machine_id: str, db: Session = Depends(get_db)):
    if not db.get(Machine, machine_id):
        raise HTTPException(404, "找不到這台機器")
    return [{"queue_id": q.queue_id, "machine_id": q.machine_id, "bed_no": q.bed_no, "queue_time": as_utc(q.queue_time), "status": q.status, "position": i + 1}
            for i, q in enumerate(waiting(db, machine_id))]


@router.get("/history")
def usage_history(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.scalars(select(UsageRecord).order_by(UsageRecord.start_time.desc()).limit(max(1, min(limit, 500))))
    return [{"usage_id": r.usage_id, "machine_id": r.machine_id, "bed_no": r.bed_no, "start_time": as_utc(r.start_time), "end_time": as_utc(r.end_time), "pickup_time": as_utc(r.pickup_time)} for r in rows]


@router.get("/events")
def events_since(after: int = 0, db: Session = Depends(get_db)):
    rows = db.scalars(select(OperationEvent).where(OperationEvent.event_id > after).order_by(OperationEvent.event_id).limit(100))
    return [{"event_id": e.event_id, "machine_id": e.machine_id, "event_type": e.event_type, "message": e.message, "created_at": as_utc(e.created_at)} for e in rows]
