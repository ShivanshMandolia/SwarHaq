from app.agent import llm
from app.agent.intent import Proposal
from app.schemas import HistoryFilter

from .test_agent_boundary import propose_with
from .test_phase2 import form, confirm
from .test_phase3 import acknowledged, command
from .test_phase41 import turn


def test_tour_navigation_is_ordered_and_limited_to_actor_pages(clients, monkeypatch):
    _, contractor, _, _ = clients
    plan = Proposal(tool="guide_tour", tour=["records", "pending", "pending", "workers"], detected_language="hi")

    def interpret(context):
        if context["tour_remaining"]:
            assert context["tour_remaining"] == ["workers"]
            return Proposal(tool="guide_tour", tour_step="next", detected_language="hi"), "active"
        return plan, "active"

    propose_with(monkeypatch, interpret)
    response = turn(contractor, "Walk me around the parts I use at work").json()
    assert response["navigation"] == "pending"
    assert response["tour_active"]
    response = turn(contractor, "Take me past this screen").json()
    assert response["navigation"] == "workers"
    assert not response["tour_active"]


def test_gemini_can_phrase_public_help_and_rephrase_the_same_topic(clients, monkeypatch):
    worker, _, _, _ = clients

    def interpret(context):
        assert "agreed rate" in context["public_product_facts"]["money"]
        if context["previous_answer_tool"]:
            assert context["previous_answer_topic"] == "money"
            return Proposal(tool="explain_previous", explanation="example", detected_language="hi", public_answer={
                "en": "For example, five accepted pieces at ten rupees each earn fifty rupees.",
                "hi": "मिसाल के लिए दस रुपये की दर से पाँच पीस मंज़ूर हों तो पचास रुपये बनते हैं।",
            }), "active"
        return Proposal(tool="help", help_topic="money", detected_language="hi", public_answer={
            "en": "Accepted pieces are the ones that count towards your confirmed pay.",
            "hi": "मंज़ूर हुए पीस की मज़दूरी ही पक्की होती है।",
        }), "active"

    propose_with(monkeypatch, interpret)

    def unexpected_generation(*_args, **_kwargs):
        raise AssertionError("No second phrasing call")

    monkeypatch.setattr(llm, "generate", unexpected_generation)
    first = turn(worker, "How does the amount become due?", reply_language="auto").json()
    assert first["conversation"]["speech"]["text"]["hi"] == "मंज़ूर हुए पीस की मज़दूरी ही पक्की होती है।"
    simpler = turn(worker, "Could you give a small example?", reply_language="auto").json()
    assert "पचास रुपये" in simpler["conversation"]["speech"]["text"]["hi"]


def test_role_filtered_work_and_receipts_are_not_screen_commands(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE8", item="Blouse sample")).status_code == 200
    metrics = (
        HistoryFilter(metric="active", item="blouse sample"),
        HistoryFilter(metric="next_due"),
        HistoryFilter(metric="payment_sources"),
    )
    proposal = Proposal(tool="history", reports=list(metrics), detected_language="en")
    propose_with(monkeypatch, lambda _: (proposal, "active"))
    turned = turn(worker, "Which jobs are active and who has paid me the most?").json()
    assert turned["history"][0]["batch_ids"] == ["PRIVATE8"]
    assert turned["history"][1]["work"][0]["due"]
    assert turned["history"][2]["payment_sources"][0]["received_paise"] == 75000
    blocked = turn(contractor, "Show open samples and receipts").json()
    assert all("PRIVATE8" not in row["batch_ids"] for row in blocked["history"])


def test_repeating_private_answer_rechecks_visibility(clients, monkeypatch):
    worker, contractor, _, _ = clients
    assert confirm(worker, form(worker, alias="PRIVATE8")).status_code == 200
    proposal = Proposal(tool="history", reports=[HistoryFilter(metric="latest_rate", before_batch="PRIVATE8")])
    propose_with(monkeypatch, lambda _: (proposal, "active"))
    assert turn(contractor, "Show comparable earlier rates for that record").status_code == 404


def test_quota_does_not_turn_an_unknown_history_request_into_a_draft(clients, monkeypatch):
    worker, _, _, _ = clients
    propose_with(monkeypatch, lambda _: (None, "quota"))
    for phrase in ("Aslam ki confirmed majdoori kitni pending hai?", "Kal Aslam se blouse mila tha kya?"):
        result = turn(worker, phrase, reply_language="auto").json()
        assert result["ai_status"] == "quota"
        assert not result.get("draft")
        assert "couldn’t reach" in result["guidance"]["text"]["en"]


def test_hindi_speech_never_uses_transliterated_help_text(clients, monkeypatch):
    worker, _, _, _ = clients
    proposed = Proposal(tool="help", help_topic="voice", detected_language="hi", public_answer={
        "en": "Tell me what you want to do.", "hi": "Aap kya kaam karna chahte ho?",
    })
    propose_with(monkeypatch, lambda _: (proposed, "active"))
    result = turn(worker, "How do I use spoken help?", reply_language="auto").json()
    assert result["conversation"]["speech"]["text"]["hi"].startswith("अपने शब्दों")


def test_rework_rejections_and_previous_rate_use_recorded_facts(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    review = command(contractor, "return A104 accepted 19 rework 4 rejected 2 reason stains; pieces 04,09 rejected stain")
    command(contractor, "haan", review["review"])
    acceptance = command(worker, "review return A104")
    command(worker, "haan", acceptance["review"])
    assert confirm(worker, form(worker, alias="B205", rate_paise=10000)).status_code == 200

    plan = Proposal(tool="history", reports=[
        HistoryFilter(metric="rework", batch_ref="A104"),
        HistoryFilter(metric="rejected", batch_ref="A104"),
        HistoryFilter(metric="latest_rate", before_batch="B205"),
    ])
    propose_with(monkeypatch, lambda _: (plan, "active"))
    result = turn(worker, "Can you explain what was sent back and what I was paid per item last time?").json()
    rework, rejected, prior = result["history"]
    assert (rework["rework"], rework["rework_paise"]) == (4, 32000)
    assert rejected["rejected_labels"] == ["A104/04", "A104/09"]
    assert prior["latest_rate"]["rate_paise"] == 8000
    assert worker.get("/batches/A104").json()["received_paise"] == 0


def test_site_tour_starts_locally_when_gemini_hits_quota(clients, monkeypatch):
    worker, contractor, _, _ = clients
    propose_with(monkeypatch, lambda _: (None, "quota"))
    for actor, request, next_section in ((worker, "putri qebiste samjhayie", "money"), (contractor, "Puri website samjhayie", "pending")):
        started = turn(actor, request, reply_language="auto").json()
        assert started["ai_status"] == "quota"
        assert started["navigation"] == "work"
        assert started["conversation"]["language"] == "hi"
        assert started["tour_active"]
        advanced = turn(actor, "आगे", reply_language="auto").json()
        assert advanced["ai_status"] == "explicit"
        assert advanced["navigation"] == next_section


def test_tour_stays_available_when_the_model_mislabels_it(clients, monkeypatch):
    worker, _, _, _ = clients
    propose_with(monkeypatch, lambda _: (Proposal(tool="help", help_topic="unavailable"), "active"))
    result = turn(worker, "पूरी वेबसाइट समझाइए", reply_language="hi").json()
    assert result["navigation"] == "work"
    assert result["tour_active"]
