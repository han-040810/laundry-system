from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Machine(Base):
    __tablename__ = "machines"

    machine_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    machine_name: Mapped[str] = mapped_column(String(50), nullable=False)
    machine_type: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="idle")
    current_bed: Mapped[str | None] = mapped_column(String(12))
    start_time: Mapped[datetime | None] = mapped_column(DateTime)
    end_time: Mapped[datetime | None] = mapped_column(DateTime)
    pickup_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    reservation_deadline: Mapped[datetime | None] = mapped_column(DateTime)
    operation_token_hash: Mapped[str | None] = mapped_column(String(64))


class Queue(Base):
    __tablename__ = "queues"

    queue_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(ForeignKey("machines.machine_id"), nullable=False, index=True)
    bed_no: Mapped[str] = mapped_column(String(12), nullable=False)
    queue_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="waiting", index=True)
    operation_token_hash: Mapped[str | None] = mapped_column(String(64))


class UsageRecord(Base):
    __tablename__ = "usage_records"

    usage_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(ForeignKey("machines.machine_id"), nullable=False, index=True)
    bed_no: Mapped[str] = mapped_column(String(12), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    pickup_time: Mapped[datetime | None] = mapped_column(DateTime)


class OperationEvent(Base):
    """Minimal activity log used to show cross-device notifications by polling."""
    __tablename__ = "operation_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(ForeignKey("machines.machine_id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
