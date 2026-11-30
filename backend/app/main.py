from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from . import domain, evidence, evidence_analysis, settlement
from .auth import (
    COOKIE_SECURE,
    create_session,
    current_user,
    public_user,
    token_hash,
    verify_password,
)
from .capabilities import capabilities
from .database import get_db
from .models import Session as LoginSession, User
from .guidance import (
    ACKNOWLEDGED,
    DECLINED,
    SHARED,
    GuidanceError,
    guide,
    navigation_guidance,
)

app = FastAPI(title="SwarHaq", version="0.1.0")


@app.middleware("http")
async def origin_guard(request: Request, call_next):
    # SameSite cookies plus origin enforcement protect browser write requests.
    origin = request.headers.get("origin")
    host = request.headers.get("x-forwarded-host", request.headers.get("host", ""))
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        from urllib.parse import urlparse

        if urlparse(origin).netloc != host:
            return Response("Cross-origin write rejected", status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class Login(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=128)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/auth/login")
def login(data: Login, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect.")
    response.set_cookie(
        "swarhaq_session",
        create_session(db, user),
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=43200,
        path="/",
    )
    return public_user(user)


@app.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    session = db.get(
        LoginSession, token_hash(request.cookies.get("swarhaq_session", ""))
    )
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie("swarhaq_session", path="/")
    return {"ok": True}


@app.get("/auth/me")
def me(actor=Depends(current_user)):
    return public_user(actor)


@app.get("/capabilities")
def feature_status():
    return capabilities()


@app.get("/guidance/navigation/{section}")
def screen_guidance(section: str, actor=Depends(current_user)):
    return navigation_guidance(actor.role, section)


@app.get("/dashboard")
def read_dashboard(actor=Depends(current_user), db: Session = Depends(get_db)):
    return domain.dashboard(db, actor)


@app.get("/batches")
def batches(actor=Depends(current_user), db: Session = Depends(get_db)):
    return [domain.batch_view(db, b) for b in domain.visible_batches(db, actor)]


@app.get("/batches/{batch_id}")
def batch_detail(
    batch_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    return domain.batch_view(db, domain.get_batch(db, actor, batch_id))


# All mutations share the same domain operations and atomic idempotency layer.
from . import batches as batch_service
from .agent.graph import process_turn, review_module
from .schemas import (
    CreateDraft,
    UpdateDraft,
    ConfirmDraft,
    VersionRequest,
    RequestId,
    Acknowledge,
    Turn,
)
from .transactions import write_once
from .models import Conversation
from sqlalchemy.exc import IntegrityError
from typing import Literal
from pydantic import StrictInt, ValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse


class SettlementPreparation(VersionRequest):
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    action: Literal["return", "payment", "review"]
    fields: dict = Field(default_factory=dict)


class EvidencePreparation(VersionRequest):
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    action: Literal["label", "share", "acknowledge"]
    piece: StrictInt | None = Field(default=None, gt=0)


class EvidenceSelection(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    version: StrictInt = Field(gt=0)


class GroupEvidencePreparation(RequestId):
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    photos: list[EvidenceSelection] = Field(min_length=2, max_length=20)


def conversation(db, actor, thread_id):
    context = db.get(Conversation, (actor.id, thread_id))
    if context is None:
        context = Conversation(actor_id=actor.id, thread_id=thread_id)
        db.add(context)
    return context


@app.get("/batches/{batch_id}/evidence")
def batch_evidence(
    batch_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    return evidence_analysis.data(db, actor, batch_id)


@app.get("/batches/{batch_id}/evidence/{evidence_id}/photo")
def batch_photo(
    batch_id: str,
    evidence_id: str,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    batch = domain.get_batch(db, actor, batch_id)
    photo = evidence.get(db, actor, batch, evidence_id)
    path = evidence.photo_path(photo.id)
    if not path.is_file():
        raise GuidanceError(
            404, "The photo file is unavailable.", "फ़ोटो की फ़ाइल उपलब्ध नहीं है।"
        )
    return FileResponse(
        path, media_type="image/jpeg", headers={"Cache-Control": "no-store"}
    )


@app.post("/batches/{batch_id}/evidence")
async def upload_photo(
    batch_id: str,
    request: Request,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    evidence.worker_only(actor)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > evidence.MAX_UPLOAD:
            raise evidence.photo_error()
        body.extend(chunk)
    try:
        data = evidence.Upload.model_validate_json(body)
    except ValidationError:
        raise GuidanceError(
            422,
            "Check the photo, condition, piece label and capture time.",
            "फ़ोटो, हालत, पीस लेबल और फ़ोटो लेने का समय जाँचें।",
        ) from None
    return await run_in_threadpool(evidence.upload, db, actor, batch_id, data)


@app.post("/batches/{batch_id}/evidence/{evidence_id}/prepare")
def prepare_evidence(
    batch_id: str,
    evidence_id: str,
    data: EvidencePreparation,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    return write_once(
        db,
        actor,
        data.request_id,
        f"prepare_evidence:{batch_id}:{evidence_id}",
        data.model_dump(),
        lambda: evidence.prepare(
            db,
            actor,
            conversation(db, actor, data.thread_id),
            batch_id,
            evidence_id,
            data.action,
            piece=data.piece,
            expected_version=data.expected_version,
        ),
    )


@app.post("/batches/{batch_id}/evidence/prepare-share")
def prepare_evidence_group(batch_id: str, data: GroupEvidencePreparation, actor=Depends(current_user), db: Session = Depends(get_db)):
    return write_once(
        db, actor, data.request_id, f"prepare_evidence_group:{batch_id}", data.model_dump(),
        lambda: evidence.prepare_group(db, actor, conversation(db, actor, data.thread_id), batch_id,
                                       [photo.model_dump() for photo in data.photos]),
    )


@app.get("/batches/{batch_id}/timeline")
def batch_timeline(
    batch_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    result = settlement.timeline(db, actor, batch_id)
    return {
        **result,
        "guidance": settlement.financial_guidance(result["batch"], "timeline"),
    }


@app.get("/batches/{batch_id}/receipt")
def batch_receipt(
    batch_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    return settlement.receipt(db, actor, batch_id)


@app.post("/batches/{batch_id}/settlement/prepare")
def prepare_settlement(
    batch_id: str,
    data: SettlementPreparation,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    def operation():
        context = conversation(db, actor, data.thread_id)
        return settlement.prepare(
            db,
            actor,
            context,
            batch_id,
            data.action,
            data.fields,
            data.expected_version,
        )

    return write_once(
        db,
        actor,
        data.request_id,
        f"prepare_settlement:{batch_id}",
        data.model_dump(),
        operation,
    )


@app.exception_handler(IntegrityError)
async def conflict_handler(request, exc):
    return await guidance_error_handler(
        request,
        GuidanceError(
            409,
            "A conflicting record already exists. Refresh and review again.",
            "ऐसा रिकॉर्ड पहले से है। ताज़ा रिकॉर्ड खोलकर फिर जाँचें।",
        ),
    )


@app.exception_handler(GuidanceError)
async def guidance_error_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "guidance": exc.guidance},
    )


@app.exception_handler(RequestValidationError)
async def invalid_request_handler(request, exc):
    import json

    response = await request_validation_exception_handler(request, exc)
    return JSONResponse(
        status_code=422,
        content={
            **json.loads(response.body),
            "guidance": guide(
                "Some fields could not be read. Check the required fields, quantity, rate and date, then try again.",
                "कुछ जानकारी पढ़ी नहीं जा सकी। ज़रूरी जानकारी, संख्या, दर और तारीख जाँचें, फिर कोशिश करें।",
            ),
        },
    )


@app.get("/parties")
def parties(actor=Depends(current_user), db: Session = Depends(get_db)):
    batch_service.worker_only(actor)
    return [
        {"id": u.id, "name": u.name}
        for u in db.scalars(select(User).where(User.role == "contractor"))
    ]


@app.post("/drafts")
def draft_create(
    data: CreateDraft, actor=Depends(current_user), db: Session = Depends(get_db)
):
    def operation():
        draft = batch_service.create_draft(
            db,
            actor,
            data.fields.model_dump(mode="json", exclude_unset=True, exclude_none=True),
        )
        if data.thread_id:
            context = db.get(Conversation, (actor.id, data.thread_id))
            if context is None:
                context = Conversation(actor_id=actor.id, thread_id=data.thread_id)
                db.add(context)
            if context.draft_id:
                old = batch_service.get_draft(db, actor, context.draft_id)
                if old.status not in ["committed", "cancelled"]:
                    old.status = "cancelled"
                    old.version += 1
            context.draft_id = draft.id
            context.batch_review = None
        view = batch_service.draft_view(db, draft)
        return {**batch_service.draft_response(view), "review": None}

    return write_once(
        db,
        actor,
        data.request_id,
        "create_draft",
        data.model_dump(mode="json", exclude={"fields": {"issued_date"}} if "issued_date" not in data.fields.model_fields_set else None),
        operation,
    )


@app.get("/drafts/{draft_id}")
def draft_read(
    draft_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    return batch_service.draft_view(db, batch_service.get_draft(db, actor, draft_id))


@app.patch("/drafts/{draft_id}")
def draft_update(
    draft_id: str,
    data: UpdateDraft,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    def operation():
        draft = batch_service.update_draft(
            db,
            actor,
            draft_id,
            data.expected_version,
            data.fields.model_dump(mode="json", exclude_unset=True),
        )
        view = batch_service.draft_view(db, draft)
        return batch_service.draft_response(view)

    return write_once(
        db,
        actor,
        data.request_id,
        f"update_draft:{draft_id}",
        data.model_dump(mode="json", exclude={"fields": {"issued_date"}} if "issued_date" not in data.fields.model_fields_set else None),
        operation,
    )


@app.post("/drafts/{draft_id}/confirm")
def draft_confirm(
    draft_id: str,
    data: ConfirmDraft,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    return write_once(
        db,
        actor,
        data.request_id,
        f"confirm_draft:{draft_id}",
        data.model_dump(mode="json"),
        lambda: batch_service.decide_draft(
            db, actor, draft_id, data.expected_version, data.decision, data.request_id
        ),
    )


@app.post("/batches/{batch_id}/share")
def batch_share(
    batch_id: str,
    data: VersionRequest,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    batch = write_once(
        db,
        actor,
        data.request_id,
        f"share:{batch_id}",
        data.model_dump(mode="json"),
        lambda: batch_service.share_batch(
            db, actor, batch_id, data.expected_version, data.request_id
        ),
    )
    return {**batch, "guidance": SHARED}


@app.get("/pending")
def pending(actor=Depends(current_user), db: Session = Depends(get_db)):
    return [
        domain.batch_view(db, b)
        for b in domain.visible_batches(db, actor)
        if b.acknowledgement == "pending"
    ]


@app.post("/batches/{batch_id}/acknowledge")
def batch_acknowledge(
    batch_id: str,
    data: Acknowledge,
    actor=Depends(current_user),
    db: Session = Depends(get_db),
):
    batch = write_once(
        db,
        actor,
        data.request_id,
        f"acknowledge:{batch_id}",
        data.model_dump(mode="json"),
        lambda: batch_service.acknowledge(
            db,
            actor,
            batch_id,
            data.expected_version,
            data.snapshot_hash,
            data.decision,
            data.request_id,
        ),
    )
    return {
        **batch,
        "guidance": (
            ACKNOWLEDGED if batch["acknowledgement"] == "acknowledged" else DECLINED
        ),
    }


@app.post("/voice/turn")
def voice_turn(data: Turn, actor=Depends(current_user), db: Session = Depends(get_db)):
    payload = data.model_dump(mode="json")
    # Optional context and submission fields preserve existing replay fingerprints.
    for key in ("review_id", "selected_batch", "selected_photo", "recent_photo_ids", "photo_step", "auto_submitted", "explicit_decision", "batch_control", "voice_input", "heard_review", "reply_language", "history_filter", "tour_control"):
        if not payload[key]:
            payload.pop(key)
    return write_once(
        db,
        actor,
        data.request_id,
        "voice_turn",
        payload,
        lambda: process_turn(db, actor, data),
    )


@app.get("/voice/threads/{thread_id}")
def thread_read(
    thread_id: str, actor=Depends(current_user), db: Session = Depends(get_db)
):
    context = db.get(Conversation, (actor.id, thread_id))
    draft = (
        batch_service.get_draft(db, actor, context.draft_id)
        if context and context.draft_id
        else None
    )
    return {
        "draft": (
            batch_service.draft_view(db, draft)
            if draft and draft.status not in ["committed", "cancelled"]
            else None
        ),
        **(
            review_module(context.batch_review).recover(db, actor, context.batch_review)
            if context and context.batch_review
            else {}
        ),
    }
