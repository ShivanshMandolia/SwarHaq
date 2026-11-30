from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt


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


class Turn(RequestId):
    text: str = Field(min_length=1, max_length=2000)
    thread_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    draft_id: str | None = Field(default=None, max_length=36)
    expected_version: int | None = Field(default=None, gt=0)
    review_id: str | None = Field(default=None, max_length=36)

    selected_batch: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    selected_photo: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    auto_submitted: bool = False
    explicit_decision: bool = False
    batch_control: BatchControl | None = None
