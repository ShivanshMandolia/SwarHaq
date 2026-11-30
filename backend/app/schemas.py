from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


CURRENT_METRICS = frozenset({
    "due", "pending", "active", "next_due", "remaining", "rework", "workers",
    "pending_returns", "pending_payments", "photos", "pending_photos",
})


class HistoryFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    metric: Literal[
        "all", "issued", "returned", "accepted", "received", "due", "pending", "rates", "peak",
        "active", "next_due", "remaining", "latest_rate", "payment_sources", "rework", "rejected",
        "batches", "workers", "pending_returns", "pending_payments", "photos", "pending_photos",
    ] = "all"
    start: date | None = None
    end: date | None = None
    period: Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month"] | None = None
    contractor: str | None = Field(default=None, min_length=1, max_length=100)
    worker: str | None = Field(default=None, min_length=1, max_length=100)
    item: str | None = Field(default=None, min_length=1, max_length=120)
    batch_ref: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    before_batch: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    status: Literal["private", "shared", "pending", "acknowledged", "declined"] | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.period and (self.start or self.end):
            raise ValueError("Choose explicit dates or a relative period")
        if self.start and self.end and self.start > self.end:
            raise ValueError("The start date follows the end date")
        if self.metric in CURRENT_METRICS and (self.period or self.start or self.end):
            raise ValueError("This current-status metric has no date filter")
        return self


class DraftFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    contractor_id: str | None = Field(default=None, max_length=36)
    item: str | None = Field(default=None, min_length=1, max_length=120)
    quantity: StrictInt | None = Field(default=None, gt=0, le=1000000)
    rate_paise: StrictInt | None = Field(default=None, gt=0, le=100000000)
    issued_date: date | None = None
    due_date: date | None = None
    material_notes: str = Field(default="", max_length=1000)
    visibility: Literal["private", "shared"] = "private"


class RequestId(BaseModel):
    request_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class CreateDraft(RequestId):
    fields: DraftFields
    thread_id: str | None = Field(
        default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )


class VersionRequest(RequestId):
    expected_version: int = Field(gt=0)


class UpdateDraft(VersionRequest):
    fields: DraftFields


class ConfirmDraft(VersionRequest):
    decision: Literal["yes", "no", "cancel"]


class Acknowledge(VersionRequest):
    decision: Literal["acknowledged", "declined"]
    snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class BatchControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal[
        "balance", "timeline", "receipt", "evidence_lookup",
        "evidence_capture", "discrepancies", "private_review",
    ]
    batch_ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    photo_id: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    piece: StrictInt | None = Field(default=None, gt=0, le=1000000)


class PhotoStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["count", "source", "label", "condition", "review"]
    token: str = Field(pattern=r"^[a-f0-9-]{36}$")


class Turn(RequestId):
    text: str = Field(min_length=1, max_length=2000)
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    draft_id: str | None = Field(default=None, max_length=36)
    expected_version: int | None = Field(default=None, gt=0)
    review_id: str | None = Field(default=None, max_length=36)

    selected_batch: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    selected_photo: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    recent_photo_ids: list[Annotated[str, Field(pattern=r"^[a-f0-9-]{36}$")]] = Field(default_factory=list, max_length=20)
    screen: Literal["home", "work", "records", "money", "pending", "workers", "returns", "help"] | None = None
    batch_panel: Literal["settlement", "timeline", "receipt", "evidence", "capture", "discrepancies"] | None = None
    photo_step: PhotoStep | None = None
    auto_submitted: bool = False
    explicit_decision: bool = False
    batch_control: BatchControl | None = None
    voice_input: Literal["live", "wispr"] | None = None
    heard_review: bool = False
    reply_language: Literal["auto", "en", "hi"] | None = None
    history_filter: HistoryFilter | None = None
    tour_control: Literal["next", "stop"] | None = None
