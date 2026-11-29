import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select
from .models import RequestResult, User


def digest(payload):
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def write_once(db, actor, request_id, scope, payload, operation):
    """Serialize each actor; batch locks also serialize different actors.

    Replay exact requests before version checks. Events and response are atomic.
    """
    db.scalar(select(User).where(User.id == actor.id).with_for_update())
    fingerprint = digest({"scope": scope, "payload": payload})
    previous = db.get(RequestResult, (actor.id, request_id))
    if previous:
        if previous.fingerprint != fingerprint:
            raise HTTPException(409, "Request ID already used for a different action.")
        return previous.result
    result = operation()
    db.add(
        RequestResult(
            actor_id=actor.id,
            request_id=request_id,
            fingerprint=fingerprint,
            result=result,
        )
    )
    db.commit()
    return result
