import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Machine, OperationEvent, Queue, UsageRecord

UTC = timezone.utc
RESERVATION_MINUTES = 5
MAX_QUEUE_SIZE = 5
WASHER_DURATIONS = {30, 35, 40, 45, 50}
DRYER_DURATIONS = {20, 40, 60, 80, 120}


def now_utc() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def check_token(expected_hash: str | None, supplied: str | None) -> None:
    if not supplied or not expected_hash or not secrets.compare_digest(expected_hash, token_hash(supplied)):
        raise HTTPException(403, "操作憑證錯誤或不屬於此瀏覽器")


def machine_lock(db: Session, machine_id: str) -> Machine:
    row = db.scalar(select(Machine).where(Machine.machine_id == machine_id).with_for_update())
    if not row:
        raise HTTPException(404, "找不到這台機器")
    return row


def waiting(db: Session, machine_id: str, lock: bool = False) -> list[Queue]:
    stmt = select(Queue).where(Queue.machine_id == machine_id, Queue.status == "waiting").order_by(Queue.queue_time, Queue.queue_id)
    if lock:
        stmt = stmt.with_for_update()
    return list(db.scalars(stmt))


def event(db: Session, machine: Machine, kind: str, message: str, now: datetime) -> None:
    db.add(OperationEvent(machine_id=machine.machine_id, event_type=kind, message=message, created_at=now))


def reserve_next(db: Session, machine: Machine, now: datetime, reason: str) -> Queue | None:
    queue = waiting(db, machine.machine_id, lock=True)
    if not queue:
        machine.reservation_deadline = None
        return None
    machine.reservation_deadline = now + timedelta(minutes=RESERVATION_MINUTES)
    event(db, machine, "queue_turn", f"{reason}；床號 {queue[0].bed_no} 請於 5 分鐘內前來使用。", now)
    return queue[0]


def sync_machine(db: Session, machine: Machine, now: datetime) -> None:
    if machine.status == "running" and machine.end_time and machine.end_time <= now:
        machine.status = "pickup"
        machine.pickup_started_at = machine.end_time
        event(db, machine, "pickup", f"床號 {machine.current_bed} 的衣物已完成，請前往取衣。", now)
    if machine.status == "idle" and machine.reservation_deadline and machine.reservation_deadline <= now:
        queue = waiting(db, machine.machine_id, lock=True)
        if queue:
            queue[0].status = "cancelled"
            event(db, machine, "reservation_expired", f"床號 {queue[0].bed_no} 保留逾時，已通知下一順位。", now)
        machine.reservation_deadline = None
        reserve_next(db, machine, now, "前一順位保留逾時")


def start_machine(db: Session, machine_id: str, bed: str, minutes: int, supplied_token: str | None = None) -> str:
    now = now_utc()
    try:
        machine = machine_lock(db, machine_id)
        sync_machine(db, machine, now)
        queue = waiting(db, machine_id, lock=True)
        if machine.status != "idle":
            raise HTTPException(409, "機器目前正在使用中或等待取衣")
        if queue and queue[0].bed_no != bed:
            raise HTTPException(409, f"機器排隊第一位是床號 {queue[0].bed_no}")
        allowed = WASHER_DURATIONS if machine.machine_type == "washer" else DRYER_DURATIONS
        if minutes not in allowed:
            raise HTTPException(422, "此機器不支援所選運轉時間")
        if any(q.bed_no == bed for q in queue):
            queue_row = next(q for q in queue if q.bed_no == bed)
            if not machine.reservation_deadline or queue[0].queue_id != queue_row.queue_id:
                raise HTTPException(409, "床號已在排隊名單中")
            queue_row.status = "completed"
        elif queue:
            raise HTTPException(409, "請由排隊第一位床號啟動")
        machine.status = "running"
        machine.current_bed = bed
        machine.start_time = now
        machine.end_time = now + timedelta(minutes=minutes)
        machine.pickup_started_at = None
        machine.reservation_deadline = None
        raw_token = secrets.token_urlsafe(32)
        machine.operation_token_hash = token_hash(raw_token)
        db.add(UsageRecord(machine_id=machine_id, bed_no=bed, start_time=now, end_time=machine.end_time))
        event(db, machine, "started", f"床號 {bed} 已開始使用 {machine.machine_name}。", now)
        db.commit()
        return raw_token
    except Exception:
        db.rollback()
        raise


def release_machine(db: Session, machine_id: str, supplied_token: str | None) -> None:
    now = now_utc()
    try:
        machine = machine_lock(db, machine_id)
        sync_machine(db, machine, now)
        check_token(machine.operation_token_hash, supplied_token)
        if machine.status != "pickup":
            raise HTTPException(409, "衣物尚未完成，不能釋出機器")
        old_bed = machine.current_bed
        if machine.start_time:
            record = db.scalar(select(UsageRecord).where(UsageRecord.machine_id == machine_id, UsageRecord.bed_no == old_bed, UsageRecord.start_time == machine.start_time).with_for_update())
            if record:
                record.pickup_time = now
        machine.status, machine.current_bed = "idle", None
        machine.start_time = machine.end_time = machine.pickup_started_at = None
        machine.operation_token_hash = None
        reserve_next(db, machine, now, f"床號 {old_bed} 已取衣，機器已釋出")
        event(db, machine, "released", f"床號 {old_bed} 已取衣並釋出 {machine.machine_name}。", now)
        db.commit()
    except Exception:
        db.rollback()
        raise


def fast_forward(db: Session, machine_id: str, supplied_token: str | None) -> None:
    now = now_utc()
    try:
        machine = machine_lock(db, machine_id)
        check_token(machine.operation_token_hash, supplied_token)
        if machine.status != "running":
            raise HTTPException(409, "只有運轉中的機器可以模擬快轉")
        machine.end_time = now + timedelta(seconds=3)
        db.commit()
    except Exception:
        db.rollback()
        raise


def add_queue(db: Session, machine_id: str, bed: str) -> tuple[int, str]:
    now = now_utc()
    try:
        machine = machine_lock(db, machine_id)
        sync_machine(db, machine, now)
        queue = waiting(db, machine_id, lock=True)
        if machine.current_bed == bed or any(q.bed_no == bed for q in queue):
            raise HTTPException(409, "此床號已使用或已在排隊名單中")
        if len(queue) >= MAX_QUEUE_SIZE:
            raise HTTPException(409, f"排隊名額已滿（最多 {MAX_QUEUE_SIZE} 人）")
        raw_token = secrets.token_urlsafe(32)
        row = Queue(machine_id=machine_id, bed_no=bed, queue_time=now, status="waiting", operation_token_hash=token_hash(raw_token))
        db.add(row)
        db.flush()
        if machine.status == "idle" and machine.reservation_deadline is None and len(queue) == 0:
            reserve_next(db, machine, now, "機器目前閒置")
        db.commit()
        return row.queue_id, raw_token
    except Exception:
        db.rollback()
        raise


def cancel_queue(db: Session, queue_id: int, supplied_token: str | None) -> None:
    try:
        target = db.get(Queue, queue_id)
        if not target:
            raise HTTPException(404, "找不到排隊紀錄")
        # Use the same machine -> queue lock order as queue creation and starts.
        machine = machine_lock(db, target.machine_id)
        row = db.scalar(select(Queue).where(Queue.queue_id == queue_id).with_for_update())
        if not row:
            raise HTTPException(404, "找不到排隊紀錄")
        check_token(row.operation_token_hash, supplied_token)
        if row.status != "waiting":
            raise HTTPException(409, "此排隊紀錄已結束")
        was_first = waiting(db, row.machine_id)[0].queue_id == row.queue_id
        row.status = "cancelled"
        if was_first and machine.status == "idle":
            machine.reservation_deadline = None
            reserve_next(db, machine, now_utc(), "前一順位已取消排隊")
        db.commit()
    except Exception:
        db.rollback()
        raise
