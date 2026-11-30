import os

from .agent import llm

PHASE = 4


def capabilities():
    gemini = llm.diagnostics()
    status = gemini["status"]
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
            "label": "Gemini contextual interpretation",
            "phase": 4,
            "status": "Working" if status == "active" else "Configured" if status == "configured" else "Local fallback",
        }
    )
    entries.extend([
        {"id": "live_voice", "label": "Live browser microphone and Wispr Flow modes", "phase": 4, "status": "Working"},
        {"id": "ledger_search", "label": "Dated work, wage and payment search", "phase": 4, "status": "Working"},
        {"id": "agent_approvals", "label": "Semantic approvals with exact readback", "phase": 4, "status": "Working"},
    ])
    return {
        "phase": PHASE,
        "ai_status": status,
        "gemini": gemini,
        "features": entries,
        "voice_diagnostics": os.getenv("VOICE_DIAGNOSTICS") == "1",
    }
