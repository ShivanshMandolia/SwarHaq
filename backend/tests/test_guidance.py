from uuid import uuid4

from .test_phase2 import confirm, form, turn


def test_hinglish_turn_guides_review_then_announces_only_after_commit(clients):
    worker, *_ = clients
    initial = turn(worker, "Aslam 25 blouse rate 80.25 rupees")
    assert initial.status_code == 200
    incomplete = initial.json()
    assert "When is the work due?" in incomplete["guidance"]["text"]["en"]
    assert "काम कब देना है" in incomplete["guidance"]["text"]["hi"]
    assert incomplete["guidance"]["details"] is None

    ready = turn(worker, "due 2026-12-04", incomplete["draft"]).json()
    guidance = ready["guidance"]
    assert guidance["text"]["hi"] == "क्या आप पुष्टि करना चाहते हैं?"
    assert "25" not in guidance["text"]["en"]
    assert "25 पीस" in guidance["details"]["hi"]
    assert "80 रुपये और 25 पैसे" in guidance["details"]["hi"]
    assert "4 दिसंबर 2026" in guidance["details"]["hi"]
    assert "80 rupees and 25 paise" in guidance["details"]["en"]
    assert worker.get("/batches/A104").status_code == 404

    paused = turn(worker, "नहीं", ready["draft"]).json()
    assert "सुधारें" in paused["guidance"]["text"]["hi"]
    old_confirmation = turn(worker, "हाँ", ready["draft"])
    assert old_confirmation.status_code == 409
    assert "मसौदा बदल" in old_confirmation.json()["guidance"]["text"]["hi"]
    assert worker.get("/batches/A104").status_code == 404

    corrected = turn(worker, "quantity 25", paused["draft"]).json()
    saved = turn(worker, "हाँ", corrected["draft"])
    assert saved.status_code == 200
    assert "सहेजा गया" in saved.json()["guidance"]["text"]["hi"]
    assert saved.json()["guidance"]["details"] is None
    assert worker.get("/batches/A104").json()["rate_paise"] == 8025


def test_navigation_guidance_has_role_scope_and_balance_details_are_private(clients):
    worker, contractor, guest, _ = clients
    response = turn(worker, "mera hisaab kholo").json()
    assert response["navigation"] == "money"
    assert response["guidance"] == worker.get("/guidance/navigation/money").json()
    assert "मेरा हिसाब" in response["guidance"]["text"]["hi"]
    assert contractor.get("/guidance/navigation/records").status_code == 404
    assert guest.get("/guidance/navigation/money").status_code == 401
    balance_reply = turn(worker, "mera hisaab dikhao").json()["guidance"]
    assert "375" in balance_reply["details"]["hi"]
    assert "375" not in balance_reply["text"]["hi"]


def test_separate_contractor_receipt_and_error_guidance(clients):
    worker, contractor, *_ = clients
    batch = confirm(worker, form(worker, "shared")).json()["batch"]
    body = {
        "expected_version": batch["version"],
        "snapshot_hash": batch["snapshot_hash"],
        "decision": "declined",
        "request_id": str(uuid4()),
    }
    route = f"/batches/{batch['id']}/acknowledge"
    declined = contractor.post(route, json=body)
    assert declined.status_code == 200
    assert "असहमति सहेज ली" in declined.json()["guidance"]["text"]["hi"]
    assert declined.json()["guidance"]["details"] is None
    stale = contractor.post(route, json={**body, "request_id": str(uuid4())})
    assert stale.status_code == 409
    assert "ताज़ा रिकॉर्ड" in stale.json()["guidance"]["text"]["hi"]
