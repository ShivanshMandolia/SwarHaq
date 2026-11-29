from uuid import uuid4

from .test_phase2 import confirm, form


def voice(
    client, command, *, review=None, thread="batch-review-thread", request_id=None
):
    body = {
        "text": command,
        "thread_id": thread,
        "request_id": request_id or str(uuid4()),
    }
    if review:
        body["review_id"] = review["id"]
    return client.post("/voice/turn", json=body)


def test_private_share_requires_current_review_and_separate_confirmation(clients):
    worker, contractor, *_ = clients
    confirm(worker, form(worker, alias="B205"))
    first = voice(worker, "share batch B205").json()
    assert "25 pieces" in first["guidance"]["details"]["en"]
    assert "B205" not in first["guidance"]["text"]["en"]
    assert contractor.get("/batches/B205").status_code == 404
    assert voice(worker, "haan").status_code == 409
    assert voice(contractor, "haan", review=first["review"]).status_code == 409
    assert (
        voice(
            worker, "haan", review=first["review"], thread="different-thread"
        ).status_code
        == 409
    )

    newer = voice(worker, "batch B205 share karo").json()["review"]
    assert newer["id"] != first["review"]["id"]
    assert voice(worker, "haan", review=first["review"]).status_code == 409
    assert worker.get("/voice/threads/batch-review-thread").json()["review"] == newer
    cancelled = voice(worker, "नहीं", review=newer)
    assert cancelled.status_code == 200 and cancelled.json()["review"] is None
    assert voice(worker, "हाँ", review=newer).status_code == 409
    assert contractor.get("/batches/B205").status_code == 404

    latest = voice(worker, "बैच B205 साझा करें").json()["review"]
    token = str(uuid4())
    shared = voice(worker, "हाँ", review=latest, request_id=token)
    assert shared.status_code == 200
    assert "साझा कर दिया" in shared.json()["guidance"]["text"]["hi"]
    assert voice(worker, "हाँ", review=latest, request_id=token).json() == shared.json()
    assert contractor.get("/batches/B205").json()["acknowledgement"] == "pending"


def test_contractor_can_acknowledge_and_decline_by_voice(clients):
    worker, contractor, *_ = clients
    confirm(worker, form(worker, "shared", "A104"))
    confirm(worker, form(worker, "shared", "B205"))
    assert voice(worker, "acknowledge batch A104").status_code == 403
    assert voice(contractor, "acknowledge batch S002").status_code == 404

    for batch, command, decision in [
        ("A104", "बैच A104 की पुष्टि करें", "acknowledged"),
        ("B205", "decline batch B205", "declined"),
    ]:
        review = voice(contractor, command).json()["review"]
        assert worker.get(f"/batches/{batch}").json()["acknowledgement"] == "pending"
        changed = voice(contractor, "haan", review=review)
        assert changed.status_code == 200
        assert changed.json()["batch"]["acknowledgement"] == decision
        assert changed.json()["batch"]["payable_paise"] == 0
    assert worker.get("/batches/B205").status_code == 200


def test_button_decision_invalidates_an_open_voice_review(clients):
    worker, contractor, *_ = clients
    batch = confirm(worker, form(worker, "shared")).json()["batch"]
    review = voice(contractor, "acknowledge batch A104").json()["review"]
    changed = contractor.post(
        "/batches/A104/acknowledge",
        json={
            "expected_version": batch["version"],
            "snapshot_hash": batch["snapshot_hash"],
            "decision": "declined",
            "request_id": str(uuid4()),
        },
    )
    assert changed.status_code == 200
    stale = voice(contractor, "yes", review=review)
    assert stale.status_code == 409
    assert "hi" in stale.json()["guidance"]["text"]
    assert worker.get("/batches/A104").json()["acknowledgement"] == "declined"
    recovered = contractor.get("/voice/threads/batch-review-thread").json()
    assert recovered["review"]["guidance"]["details"] is None
