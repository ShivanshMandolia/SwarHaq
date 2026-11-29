"""Idempotent fictional records; never seeds live aliases A104/B205."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.auth import hash_password
from app.database import SessionLocal
from app.models import Batch, Event, User


def seed(db):
    if not db.get(User, "worker-demo"):
        db.add_all(
            [
                User(
                    id="worker-demo",
                    name="Shabana",
                    email="worker@swarhaq.demo",
                    password_hash=hash_password("WorkerDemo123!"),
                    role="worker",
                ),
                User(
                    id="contractor-demo",
                    name="Aslam",
                    email="contractor@swarhaq.demo",
                    password_hash=hash_password("ContractorDemo123!"),
                    role="contractor",
                ),
            ]
        )
        db.flush()
    for batch_id, qty, rate, private in [
        ("S001", 20, 7500, False),
        ("S002", 12, 10000, True),
    ]:
        if db.get(Batch, batch_id):
            continue
        db.add(
            Batch(
                id=batch_id,
                worker_id="worker-demo",
                contractor_id="contractor-demo",
                item="Blouse stitching" if batch_id == "S001" else "Embroidery",
                quantity=qty,
                rate_paise=rate,
                due_date=datetime.now(ZoneInfo("Asia/Kolkata")).date()
                + timedelta(days=4),
                material_notes=(
                    "Fictional sample · cotton pieces"
                    if not private
                    else "Private fictional work note"
                ),
                visibility="private" if private else "shared",
                acknowledgement="not_shared" if private else "acknowledged",
                is_demo=True,
            )
        )
        db.flush()
        db.add(
            Event(
                batch_id=batch_id,
                actor_id="worker-demo",
                type="demo_issue",
                payload={"quantity": qty, "rate_paise": rate},
                request_id=f"seed-{batch_id}",
            )
        )
        if batch_id == "S001":
            db.add_all(
                [
                    Event(
                        batch_id=batch_id,
                        actor_id="contractor-demo",
                        type="demo_outcome",
                        payload={"accepted": 15, "rework": 3, "disputed": 2},
                        request_id="seed-outcome-S001",
                    ),
                    Event(
                        batch_id=batch_id,
                        actor_id="worker-demo",
                        type="demo_payment_confirmed",
                        payload={"amount_paise": 75000},
                        request_id="seed-payment-S001",
                    ),
                ]
            )
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as db:
        seed(db)
