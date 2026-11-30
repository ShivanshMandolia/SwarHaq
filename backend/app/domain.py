from sqlalchemy import func, select
from .models import Batch, Event, Evidence, SettlementProposal, User
from .snapshots import snapshot_for
from .transactions import digest
from .guidance import GuidanceError


def scope_batches(stmt, actor):
    if actor.role == "worker":
        return stmt.where(Batch.worker_id == actor.id)
    return stmt.where(Batch.contractor_id == actor.id, Batch.visibility == "shared")


def visible_batches(db, actor):
    return list(db.scalars(scope_batches(select(Batch), actor).order_by(Batch.created_at.desc(), Batch.id)))


def get_batch(db, actor, batch_id, lock=False):
    stmt = select(Batch).where(Batch.id == batch_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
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


def batch_events(db, batch):
    return list(db.scalars(select(Event).where(Event.batch_id == batch.id).order_by(Event.created_at, Event.id)))


OUTCOMES = ("accepted", "rework", "rejected", "disputed")


def projection(db, batch, events=None):
    payable = received = rework = disputed = rejected = 0
    returned = False
    counts = dict.fromkeys(OUTCOMES, 0)
    for event in batch_events(db, batch) if events is None else events:
        if event.type in ("demo_outcome", "return_confirmed"):
            returned = True
            rate = event.payload.get("rate_paise", batch.rate_paise)
            for key in OUTCOMES:
                counts[key] += event.payload.get(key, 0)
            payable += event.payload["accepted"] * rate
            rework += event.payload["rework"] * rate
            disputed += event.payload["disputed"] * rate
            rejected += event.payload.get("rejected", 0) * rate
        elif event.type in ("demo_payment_confirmed", "payment_confirmed"):
            received += event.payload["amount_paise"]
    return {
        "potential_paise": batch.quantity * batch.rate_paise,
        "payable_paise": payable,
        "received_paise": received,
        "balance_paise": payable - received,
        "pending_paise": rework,
        "rework_paise": rework,
        "disputed_paise": disputed,
        "rejected_paise": rejected,
        "unresolved_paise": rework + disputed,
        "outcomes": counts,
        "return_confirmed": returned,
    }


def _batch_view(db, batch):
    pending_kind = db.scalar(select(SettlementProposal.kind).where(SettlementProposal.batch_id == batch.id, SettlementProposal.status == "pending"))
    return {
        "id": batch.id,
        "worker_id": batch.worker_id,
        "worker": db.get(User, batch.worker_id).name,
        "contractor_id": batch.contractor_id,
        "contractor": db.get(User, batch.contractor_id).name,
        "item": batch.item,
        "quantity": batch.quantity,
        "rate_paise": batch.rate_paise,
        "issued_date": batch.issued_date.isoformat() if batch.issued_date else None,
        "due_date": str(batch.due_date),
        "material_notes": batch.material_notes,
        "visibility": batch.visibility,
        "acknowledgement": batch.acknowledgement,
        "version": batch.version,
        "terms_version": batch.terms_version,
        "is_demo": batch.is_demo,
        "settlement_pending": pending_kind,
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
        "rejected_paise",
        "unresolved_paise",
    ]
    awaiting_evidence = {}
    if actor.role == "contractor" and rows:
        awaiting_evidence = dict(db.execute(
            select(Evidence.batch_id, func.count(Evidence.id))
            .where(Evidence.batch_id.in_([row["id"] for row in rows]), Evidence.visibility == "shared")
            .group_by(Evidence.batch_id)
        ).all())
    return {
        "batches": rows,
        "totals": {k: sum(b[k] for b in rows) for k in keys},
        "pending_count": sum(b["acknowledgement"] == "pending" for b in rows),
        "settlement_pending_count": sum(bool(b["settlement_pending"]) for b in rows),
        "awaiting_evidence": awaiting_evidence,
        "workers": list(
            {
                b["worker_id"]: {"id": b["worker_id"], "name": b["worker"]}
                for b in rows
            }.values()
        ),
    }


def batch_view(db, batch):
    return {**_batch_view(db, batch), "snapshot_hash": digest(snapshot_for(batch))}
