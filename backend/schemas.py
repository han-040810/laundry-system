from datetime import datetime

from pydantic import BaseModel, Field


class StartRequest(BaseModel):
    bed_no: str = Field(min_length=1, max_length=12, pattern=r"^\d{3}-\d$")
    duration_minutes: int = Field(ge=20, le=120)


class QueueRequest(BaseModel):
    machine_id: str = Field(min_length=1, max_length=10)
    bed_no: str = Field(min_length=1, max_length=12, pattern=r"^\d{3}-\d$")


class MachineOut(BaseModel):
    machine_id: str
    machine_name: str
    machine_type: str
    status: str
    current_bed: str | None
    start_time: datetime | None
    end_time: datetime | None
    pickup_started_at: datetime | None
    reservation_deadline: datetime | None
    remaining_seconds: int
    pickup_elapsed_seconds: int
    queue: list[dict]


class QueueOut(BaseModel):
    queue_id: int
    machine_id: str
    bed_no: str
    queue_time: datetime
    status: str
    position: int


class UsageOut(BaseModel):
    usage_id: int
    machine_id: str
    bed_no: str
    start_time: datetime
    end_time: datetime
    pickup_time: datetime | None
