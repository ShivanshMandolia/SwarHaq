"""Render authoritative guidance through a small, validated conversation plan."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from ..guidance import guide


class LocalizedReply(BaseModel):
    en: str = Field(min_length=1, max_length=2400)
    hi: str = Field(min_length=1, max_length=2400)


class ReplyText(BaseModel):
    text: LocalizedReply
    details: LocalizedReply | None = None


class ConversationReply(BaseModel):
    reply: ReplyText
    speech: ReplyText
    language: Literal["en", "hi"]
    status: Literal[
        "awaiting_confirmation", "awaiting_clarification", "session_ended",
        "operation_completed", "paused", "cancelled", "conversation",
    ]
    clarification: str | None
    approval_required: bool
    phrasing: str


ASK = (
    "Does that look right? Tell me if you'd like a change, or say so when you're ready to confirm.",
    "सब सही है? कुछ बदलना हो तो बताइए। सही हो तो अपनी पुष्टि बताइए।",
)


def language_for(turn, proposal, saved):
    if turn.reply_language in ("hi", "en"):
        return turn.reply_language
    if proposal and proposal.detected_language:
        return proposal.detected_language
    # Keep the preceding language for names, bare answers and tool syntax.
    if re.search(r"[\u0900-\u097F]", turn.text) or re.search(r"\b(mujhe|mera|kitn[aei]|baaki|baki|paise|pichle|batao|tareekh|kar dijiye|kapde|daag|sakti|kya)\b", turn.text.casefold()):
        return "hi"
    return saved.get("language") or "en"


def render(state, result):
    turn = state["runtime"]["turn"]
    proposal = state.get("proposal")
    saved = state["conversation"].voice_context or {}
    guidance = result["guidance"]
    draft = result.get("draft") or {}
    outcome = (
        "awaiting_confirmation" if result["confirmation_required"]
        else "awaiting_clarification" if result.get("_question") or draft.get("missing") and state["intent"] == "issue"
        else "session_ended" if result.get("end_voice_session")
        else "operation_completed" if state["intent"] == "confirm" and result.get("batch")
        else "paused" if state["intent"] in ("pause", "deny")
        else "cancelled" if state["intent"] == "cancel"
        else "conversation"
    )
    language = language_for(turn, proposal, saved)
    if (action := result.get("client_action")) and action.get("type") == "language":
        language = action["language"]
    text = dict(guidance["text"])
    phrasing = "ledger" if guidance.get("details") else "fallback"
    if outcome == "operation_completed" and draft.get("status") == "committed":
        text["en"] += " Did any pieces arrive damaged? I can help you record a photo."
        text["hi"] += " क्या कोई पीस पहले से खराब था? चाहें तो उसकी फ़ोटो दर्ज करें।"
    if (
        result.get("_help_scope") and outcome == "conversation" and state["provider_status"] == "active"
        and proposal and proposal.public_answer
        and proposal.answer_section == result.get("navigation")
    ):
        candidate = proposal.public_answer.model_dump()
        hindi_letters = [char for char in candidate["hi"] if char.isalpha()]
        devanagari = sum("\u0900" <= char <= "\u097f" for char in hindi_letters)
        if devanagari * 2 > len(hindi_letters) and all(not re.search(r"https?://|[<>{}`]", value) for value in candidate.values()):
            text = candidate
            phrasing = "active"
            if result.get("tour_active"):
                text["en"] += " Say ‘next’ when you’re ready."
                text["hi"] += " आगे बढ़ने के लिए ‘आगे’ कहिए।"
    details = guidance.get("details")
    if outcome == "awaiting_confirmation" and details and turn.reply_language:
        text = dict(zip(("en", "hi"), ASK))
        if result.get("readback_required"):
            text = {
                "en": "It’s still a draft. Listen to the details before confirming by voice, or review them on screen and use Confirm.",
                "hi": "अभी मसौदा सहेजा नहीं गया है। बोलकर पुष्टि से पहले विवरण सुनिए, या स्क्रीन पर देखकर पुष्टि का बटन दबाइए।",
            }
    message = guide(text["en"], text["hi"], details=details)
    return ConversationReply(
        reply=message, speech=message, language=language, status=outcome,
        clarification=result.get("_question"), approval_required=result["confirmation_required"],
        phrasing=phrasing,
    ).model_dump()
