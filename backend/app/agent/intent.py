"""Typed proposals. No operation in this schema approves a business record."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from ..piece_labels import PieceFinding
from ..schemas import HistoryFilter

Tool = Literal[
    "issue", "edit_draft", "query", "list_work", "navigate", "share_batch", "acknowledge_batch",
    "decline_batch", "return", "return_review", "payment", "edit_settlement", "review_return", "review_payment",
    "balance", "timeline", "rejection_reason", "receipt", "whatsapp_prepare",
    "evidence_lookup", "evidence_capture", "evidence_label", "evidence_share", "evidence_share_group",
    "evidence_acknowledge", "discrepancies", "private_review", "camera_open",
    "camera_capture", "camera_close", "photo_save", "photo_answer", "language", "replay",
    "read_details", "cancel_request", "clarify", "history", "help", "guide_tour", "resume", "decision", "end_session", "explain_previous",
]
Question = Literal[
    "intent", "batch", "contractor", "photo", "photos", "piece", "reason", "accepted",
    "amount", "reference", "language", "item", "quantity", "rate", "deadline",
    "issue_date", "condition", "label", "history_date", "history_metric", "current_status_date",
    "draft_change", "proposal_change",
    "rework_count", "rejected_count", "disputed_count", "rework_instruction",
]
Condition = Literal["stain", "tear", "defect", "other"]
HelpTopic = Literal[
    "greeting", "overview", "voice", "issue", "visibility", "acknowledgement", "evidence", "money", "returns", "receipt", "unavailable",
]
TourSection = Literal["home", "work", "money", "records", "pending", "workers", "returns", "help"]


class PublicAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    en: str = Field(min_length=1, max_length=520)
    hi: str = Field(min_length=1, max_length=520)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tool: Tool
    question: Question | None = None
    batch_ref: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    section: Literal["home", "work", "money", "records", "new", "pending", "workers", "returns", "help", "back"] | None = None
    new_draft: bool = False

    # Issue terms. Identity and prior terms are resolved server-side.
    batch_id: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    contractor: str | None = Field(default=None, min_length=1, max_length=100)
    item: str | None = Field(default=None, min_length=1, max_length=120)
    quantity: StrictInt | None = Field(default=None, gt=0, le=1000000)
    rate_paise: StrictInt | None = Field(default=None, gt=0, le=100000000)
    issued_date: date | None = None
    due_date: date | None = None
    material_notes: str | None = Field(default=None, max_length=1000)
    visibility: Literal["private", "shared"] | None = None
    source_batch: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9-]{1,31}$")
    reuse: list[Literal["item", "contractor", "rate_paise"]] = Field(default_factory=list, max_length=3)
    rate_change_paise: StrictInt | None = Field(default=None, ge=-100000000, le=100000000)

    # Return and payment proposals.
    accepted: StrictInt | None = Field(default=None, ge=0, le=1000000)
    rework: StrictInt | None = Field(default=None, ge=0, le=1000000)
    rejected: StrictInt | None = Field(default=None, ge=0, le=1000000)
    disputed: StrictInt | None = Field(default=None, ge=0, le=1000000)
    reason: str | None = Field(default=None, max_length=500)
    rework_instruction: str | None = Field(default=None, min_length=1, max_length=500)
    findings: list[PieceFinding] | None = Field(default=None, max_length=200)
    amount_paise: StrictInt | None = Field(default=None, gt=0, le=100000000000000)
    reference: str | None = Field(default=None, min_length=1, max_length=80)

    # Evidence and allowlisted frontend actions.
    photo_id: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    photo_pieces: list[Annotated[StrictInt, Field(gt=0, le=1000000)]] = Field(default_factory=list, max_length=20)
    latest_photo: bool = False
    piece: StrictInt | None = Field(default=None, gt=0, le=1000000)
    new_piece: StrictInt | None = Field(default=None, gt=0, le=1000000)
    unlabelled: bool = False
    condition: Condition | None = None
    photo_count: StrictInt | None = Field(default=None, ge=1, le=20)
    notes: str | None = Field(default=None, max_length=1000)
    language: Literal["en", "hi"] | None = None
    detected_language: Literal["en", "hi"] | None = None
    decision: Literal["approve", "refuse", "pause", "cancel", "uncertain"] | None = None
    reports: list[HistoryFilter] = Field(default_factory=list, max_length=3)
    compare: bool = False
    help_topic: HelpTopic = "overview"
    tour: list[TourSection] = Field(default_factory=list, max_length=6)
    tour_step: Literal["next", "stop"] | None = None
    public_answer: PublicAnswer | None = None
    answer_section: TourSection | None = None
    explanation: Literal["plain", "example"] | None = None
    evidence_ack_status: bool = False


class PhotoAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_count: StrictInt | None = Field(default=None, ge=1, le=20)
    piece: StrictInt | None = Field(default=None, gt=0, le=1000000)
    unlabelled: bool = False
    condition: Condition | None = None


TOOLS_BY_ROLE = {
    "worker": frozenset({
        "issue", "edit_draft", "share_batch", "review_return", "review_payment", "evidence_capture",
        "evidence_label", "evidence_share", "evidence_share_group", "private_review", "camera_open",
        "camera_capture", "camera_close", "photo_save", "photo_answer",
    }),
    "contractor": frozenset({
        "acknowledge_batch", "decline_batch", "return", "return_review", "payment", "edit_settlement", "evidence_acknowledge",
    }),
}
COMMON_TOOLS = frozenset({
    "query", "list_work", "navigate", "balance", "timeline", "rejection_reason",
    "receipt", "whatsapp_prepare", "evidence_lookup", "discrepancies", "language",
    "replay", "read_details", "cancel_request", "clarify", "history", "help", "guide_tour", "resume", "decision", "end_session", "explain_previous",
})


def allowed_tools(role):
    return COMMON_TOOLS | TOOLS_BY_ROLE[role]
