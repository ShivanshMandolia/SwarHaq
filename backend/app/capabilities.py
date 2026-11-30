import os

PHASE = 4


def capabilities():
    enabled = (
        bool(os.getenv("LLM_API_KEY")) and os.getenv("AI_MODE", "auto") != "disabled"
    )
    features = [
        ("dashboards", "Dashboards and batch details", 1),
        ("issue", "Batch creation and voice commands", 2),
        ("spoken_guidance", "Hindi and English spoken guidance", 2),
        ("acknowledgement", "Contractor acknowledgement", 2),
        ("returns", "Returns and wage acceptance", 3),
        ("payments", "Payment receipt and why-timeline", 3),
        ("sharing", "WhatsApp receipt sharing", 3),
        ("evidence", "Evidence and discrepancy flags", 4),
        ("rework", "Partial returns and rework", 5),
        ("disputes", "Dispute resolution", 6),
        ("allocation", "Multi-batch payments", 7),
        ("exports", "Advanced voice and export", 8),
        ("offline", "Sync and offline recovery", 9),
        ("languages", "More languages and reminders", 10),
        ("vision", "Assistive vision and mediation", 11),
    ]
    entries = [
        {
            "id": i,
            "label": label,
            "phase": p,
            "status": "Working" if p <= PHASE else f"Pending · Phase {p}",
        }
        for i, label, p in features
    ]
    entries.append(
        {
            "id": "optional_ai",
            "label": "Optional LLM extraction",
            "phase": 2,
            "status": "Working" if enabled else "Needs key / unavailable",
        }
    )
    status = (
        "AI enhancement: configured (fallback on provider failure)"
        if enabled
        else (
            "AI enhancement: disabled"
            if os.getenv("LLM_API_KEY")
            else "AI enhancement: key not set"
        )
    )
    return {
        "phase": PHASE,
        "ai_status": status,
        "features": entries,
        "voice_diagnostics": os.getenv("VOICE_DIAGNOSTICS") == "1",
    }
