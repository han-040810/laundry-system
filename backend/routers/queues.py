from datetime import timezone

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Machine, Queue
from ..schemas import QueueRequest
from ..services.machine_service import add_queue, cancel_queue

router = APIRouter(prefix="/api/queues", tags=["queues"])


@router.post("", status_code=201)
def create_queue(body: QueueRequest, db: Session = Depends(get_db)):
    queue_id, token = add_queue(db, body.machine_id, body.bed_no.upper())
    row = db.get(Queue, queue_id)
    prior = list(db.scalars(select(Queue).where(Queue.machine_id == row.machine_id, Queue.status == "waiting", Queue.queue_time <= row.queue_time).order_by(Queue.queue_time, Queue.queue_id)))
    return {"queue_id": queue_id, "machine_id": row.machine_id, "bed_no": row.bed_no, "queue_time": row.queue_time.replace(tzinfo=timezone.utc), "status": row.status, "position": len(prior), "operation_token": token}


@router.delete("/{queue_id}")
def delete_queue(queue_id: int, x_operation_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    cancel_queue(db, queue_id, x_operation_token)
    return {"message": "已取消排隊"}
