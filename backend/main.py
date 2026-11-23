from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .models import Machine
from .routers import machines, queues

app = FastAPI(title="宿舍洗衣房即時狀態與預約系統", version="1.0.0")
app.include_router(machines.router)
app.include_router(queues.router)


@app.on_event("startup")
def initialize_database():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        defaults = [("washer1", "洗衣機 1", "washer"), ("washer2", "洗衣機 2", "washer"), ("dryer1", "烘乾機 1", "dryer")]
        for machine_id, name, kind in defaults:
            if not db.get(Machine, machine_id):
                db.add(Machine(machine_id=machine_id, machine_name=name, machine_type=kind, status="idle"))
        db.commit()


@app.get("/api/health")
def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True), name="frontend")
