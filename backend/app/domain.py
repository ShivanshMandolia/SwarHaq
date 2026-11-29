from sqlalchemy import select
from .models import Batch, Event, User
from .snapshots import snapshot_for
from .transactions import digest
from .guidance import GuidanceError


def visible_batches(db, actor):
    stmt = select(Batch)
    if actor.role == "worker":
        stmt = stmt.where(Batch.worker_id == actor.id)
    else:
        stmt = stmt.where(Batch.contractor_id == actor.id, Batch.visibility == "shared")
    return list(db.scalars(stmt.order_by(Batch.created_at.desc(), Batch.id)))


def get_batch(db, actor, batch_id, lock=False):
    stmt = select(Batch).where(Batch.id == batch_id)
    if lock:
        stmt = stmt.with_for_update()
    batch = db.scalar(stmt)
    if (
        not batch
        or (actor.role == "worker" and batch.worker_id != actor.id)
        or (
            actor.role == "contractor"
            and (batch.contractor_id != actor.id or batch.visibility != "shared")
        )
    ):
        raise GuidanceError(404, "Batch not found.", "बैच नहीं मिला। सूची में से कोई बैच चुनें।")
    return batch


def projection(db, batch):
    payable = received = pending = disputed = 0
    for event in db.scalars(select(Event).where(Event.batch_id == batch.id)):
        # Only fictional historical seed events exist before Phase 3.
        if event.type == "demo_outcome":
            payable += event.payload["accepted"] * batch.rate_paise
            pending += event.payload["rework"] * batch.rate_paise
            disputed += event.payload["disputed"] * batch.rate_paise
        elif event.type == "demo_payment_confirmed":
            received += event.payload["amount_paise"]
    return {
        "potential_paise": batch.quantity * batch.rate_paise,
        "payable_paise": payable,
        "received_paise": received,
        "balance_paise": payable - received,
        "pending_paise": pending,
        "disputed_paise": disputed,
    }


def _batch_view(db, batch):
    return {
        "id": batch.id,
        "worker_id": batch.worker_id,
        "worker": db.get(User, batch.worker_id).name,
        "contractor_id": batch.contractor_id,
        "contractor": db.get(User, batch.contractor_id).name,
        "item": batch.item,
        "quantity": batch.quantity,
        "rate_paise": batch.rate_paise,
        "due_date": str(batch.due_date),
        "material_notes": batch.material_notes,
        "visibility": batch.visibility,
        "acknowledgement": batch.acknowledgement,
        "version": batch.version,
        "terms_version": batch.terms_version,
        "is_demo": batch.is_demo,
        **projection(db, batch),
    }


def dashboard(db, actor):
    rows = [batch_view(db, b) for b in visible_batches(db, actor)]
    keys = [
        "potential_paise",
        "payable_paise",
        "received_paise",
        "balance_paise",
        "pending_paise",
        "disputed_paise",
    ]
    return {
        "batches": rows,
        "totals": {k: sum(b[k] for b in rows) for k in keys},
        "pending_count": sum(b["acknowledgement"] == "pending" for b in rows),
        "workers": list(
            {
                b["worker_id"]: {"id": b["worker_id"], "name": b["worker"]}
                for b in rows
            }.values()
        ),
    }


def batch_view(db, batch):
    return {**_batch_view(db, batch), "snapshot_hash": digest(snapshot_for(batch))}
