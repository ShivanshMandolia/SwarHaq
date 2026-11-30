from base64 import b64encode
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image, PngImagePlugin

from .test_phase3 import acknowledged, command, prepare
from .test_phase41 import turn


@pytest.fixture(autouse=True)
def photo_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "photos"))


def upload(
    client, batch, piece, condition="stain", *, image=None, key=None, status=200
):
    if image is None:
        photo = BytesIO()
        tags = PngImagePlugin.PngInfo()
        tags.add_text("fictional", "metadata must be removed")
        Image.new("RGB", (14, 10), (230, 210, 200)).save(
            photo, format="PNG", pnginfo=tags
        )
        image = b64encode(photo.getvalue()).decode()
    response = client.post(
        f"/batches/{batch['id']}/evidence",
        json={
            "expected_version": batch["version"],
            "request_id": key or str(uuid4()),
            "image_base64": image,
            "piece": piece,
            "condition": condition,
            "notes": "Visible at handover",
            "captured_at": "2026-11-20T12:34:00+05:30",
        },
    )
    assert response.status_code == status, response.text
    return response.json()


def evidence(client, alias="A104"):
    return client.get(f"/batches/{alias}/evidence").json()


def test_group_sharing_confirms_exact_photos_once_and_leaves_separate_acknowledgements(clients):
    worker, contractor, _, _ = clients
    batch = acknowledged(worker, contractor)
    four = upload(worker, batch, 4, "stain")["evidence"]
    nine = upload(worker, batch, 9, "tear")["evidence"]
    upload(worker, batch, 12, "defect")
    context = {"selected_batch": "A104", "recent_photo_ids": [four["id"], nine["id"]]}
    phrase = "Ye dono photo Aslam bhai ko bhi dikha do."
    assert turn(worker, phrase, selected_batch="A104").json()["conversation"]["clarification"] == "photos"
    assert turn(worker, "Ye dono photo Ravi ko dikha do", **context).status_code == 422
    listing = turn(worker, "Which photos did I save?", selected_batch="A104", selected_photo=four["id"]).json()
    assert "Piece 04, stain" in listing["conversation"]["speech"]["details"]["en"]
    assert "Piece 09, tear" in listing["conversation"]["speech"]["details"]["en"]

    staged = turn(worker, phrase, **context).json()["review"]
    assert [photo["label"] for photo in staged["photos"]] == ["A104/04", "A104/09"]
    assert evidence(contractor)["evidence"] == []
    selection = {"thread_id": "group-button", "request_id": str(uuid4()),
                 "photos": [{"id": four["id"], "version": 1}, {"id": nine["id"], "version": 1}]}
    assert contractor.post("/batches/A104/evidence/prepare-share", json=selection).status_code == 403
    assert worker.post("/batches/A104/evidence/prepare-share", json=selection).status_code == 200
    moved = command(worker, "label evidence A104 09 as 08", thread="version-test")["review"]
    command(worker, "haan", moved, thread="version-test")
    assert worker.post("/batches/A104/evidence/prepare-share", json={**selection, "request_id": str(uuid4())}).status_code == 409
    assert turn(worker, "haan", review_id=staged["id"]).status_code == 409
    assert evidence(contractor)["evidence"] == []

    staged = turn(worker, phrase, **context).json()["review"]
    confirmation = {"review_id": staged["id"], "voice_input": "wispr", "request_id": str(uuid4())}
    response = turn(worker, "haan", **confirmation)
    assert response.status_code == 200 and "Shared 2 photos" in response.json()["response_text"]
    assert turn(worker, "haan", **confirmation).json() == response.json()
    assert {photo["label"]: photo["visibility"] for photo in evidence(contractor)["evidence"]} == {"A104/04": "shared", "A104/08": "shared"}
    acknowledgement = command(contractor, "acknowledge evidence A104/04")["review"]
    command(contractor, "haan", acknowledgement)
    assert {photo["label"]: photo["visibility"] for photo in evidence(contractor)["evidence"]} == {"A104/04": "acknowledged", "A104/08": "shared"}
    acknowledgement = command(contractor, "acknowledge evidence A104/08")["review"]
    command(contractor, "haan", acknowledgement)
    assert all(photo["visibility"] == "acknowledged" for photo in evidence(contractor)["evidence"])


def test_final_workspace_flow_keeps_wages_events_and_evidence_scoped(clients):
    from .test_phase2 import confirm, form

    worker, contractor, _, _ = clients
    batch = confirm(worker, form(worker, alias="A104")).json()["batch"]
    assert contractor.get("/batches/A104/timeline").status_code == 404
    command(worker, "haan", command(worker, "share batch A104")["review"])
    command(contractor, "haan", command(contractor, "acknowledge batch A104")["review"])
    batch = worker.get("/batches/A104").json()
    photos = [upload(worker, batch, number)["evidence"] for number in (4, 9)]
    private = upload(worker, batch, 12, "tear")["evidence"]
    selection = {"thread_id": "settlement-thread", "request_id": str(uuid4()),
                 "photos": [{"id": photo["id"], "version": photo["version"]} for photo in photos]}
    assert worker.get("/dashboard").json()["awaiting_evidence"] == {}
    assert contractor.get("/dashboard").json()["awaiting_evidence"] == {}
    review = worker.post("/batches/A104/evidence/prepare-share", json=selection).json()["review"]
    command(worker, "haan", review)
    assert contractor.get("/dashboard").json()["awaiting_evidence"] == {"A104": 2}
    for index, label in enumerate(("04", "09"), 1):
        command(contractor, "haan", command(contractor, f"acknowledge evidence A104/{label}")["review"])
        assert contractor.get("/dashboard").json()["awaiting_evidence"] == ({"A104": 1} if index == 1 else {})
    assert contractor.get(f"/batches/A104/evidence/{private['id']}/photo").status_code == 404
    batch = worker.get("/batches/A104").json()
    returned = prepare(contractor, batch, "return", {
        "accepted": 19, "rework": 4, "disputed": 2, "reason": "Stains",
        "findings": [{"piece": piece, "condition": "stain", "outcome": "disputed"} for piece in (4, 9)],
    })
    pending = command(contractor, "haan", returned["review"])["batch"]
    accepted = command(worker, "haan", prepare(worker, pending, "review")["review"])["batch"]
    assert [accepted[key] for key in ("potential_paise", "payable_paise", "rework_paise", "disputed_paise", "unresolved_paise")] == [
        200000, 152000, 32000, 16000, 48000,
    ]
    command(worker, "haan", command(worker, "draft dispute review A104/04")["review"])
    worker_evidence = evidence(worker)
    assert [item["piece"] for item in worker_evidence["discrepancies"]] == [4, 9]
    assert worker_evidence["return_sources"][worker_evidence["discrepancies"][0]["return_id"]]["piece_paise"] == 8000
    assert worker_evidence["review_drafts"] and evidence(contractor)["review_drafts"] == []
    assert set(evidence(contractor)["photo_details"]) == {photo["id"] for photo in photos}
    for photo in evidence(contractor)["photo_details"].values():
        assert photo["uploader"] and photo["shared_at"] and photo["acknowledged_at"]

    payment = prepare(contractor, accepted, "payment", {"amount_paise": 152000, "reference": "fictional-cash"})
    declared = command(contractor, "haan", payment["review"])["batch"]
    assert (declared["received_paise"], declared["balance_paise"], declared["settlement_pending"]) == (0, 152000, "payment")
    receipt = prepare(worker, declared, "review")["review"]
    paid = command(worker, "haan", receipt)["batch"]
    command(worker, "haan", receipt, status=409)
    assert (paid["received_paise"], paid["balance_paise"], paid["unresolved_paise"]) == (152000, 0, 48000)
    assert worker.get("/batches/A104").json() == contractor.get("/batches/A104").json()
    for client in (worker, contractor):
        timeline = client.get("/batches/A104/timeline").json()["events"]
        assert all(event["actor"] and event["at"] for event in timeline)
        assert sum(event["type"] == "evidence_acknowledge" for event in timeline) == 2
        assert ("evidence_recorded" in {event["type"] for event in timeline}) == (client is worker)
        assert timeline[-1]["type"] == "payment_confirmed"
    text = worker.get("/batches/A104/receipt").json()["text"]["en"]
    assert all(value in text for value in ("25 pieces", "19 accepted", "1520", "320", "160"))
    assert "fictional-cash" not in text and "A104/04" not in text


def return_with_findings(worker, contractor, alias, pieces):
    part = ",".join(str(piece) for piece in pieces)
    draft = command(
        contractor,
        f"return {alias} accepted {25 - len(pieces)} rejected {len(pieces)} reason stains; pieces {part} rejected stain",
    )
    pending = command(contractor, "haan", draft["review"])["batch"]
    return pending, command(worker, f"review return {alias}")["review"]


def test_a104_matching_photos_are_private_and_neutral(clients):
    worker, contractor, guest, _ = clients
    batch = acknowledged(worker, contractor)
    assert command(worker, "photo lo A104")["panel"] == "capture"
    key = str(uuid4())
    p4 = upload(worker, batch, 4, key=key)["evidence"]
    assert upload(worker, batch, 4, key=key)["evidence"] == p4
    p9 = upload(worker, batch, 9)["evidence"]
    hidden = upload(worker, batch, None)["evidence"]
    assert hidden["label"] is None and hidden["labelled_at"] is None
    assert p4["label"] == "A104/04" and p9["label"] == "A104/09"
    path = f"/batches/A104/evidence/{p4['id']}/photo"
    photo = worker.get(path)
    assert photo.headers["content-type"] == "image/jpeg"
    assert photo.headers["cache-control"] == "no-store"
    assert b"metadata must be removed" not in photo.content
    assert contractor.get(path).status_code == 404
    assert guest.get(path).status_code == 401
    assert evidence(contractor)["evidence"] == []
    upload(contractor, batch, 4, status=403)
    lookup = command(worker, "फ़ोटो दिखाएं A104/04")
    assert lookup["evidence"]["id"] == p4["id"]
    share = command(worker, "share evidence A104/04")
    command(worker, "haan", share["review"])
    assert contractor.get(path).content == photo.content
    seen = command(contractor, "acknowledge evidence A104/04")
    command(contractor, "haan", seen["review"])
    assert evidence(contractor)["evidence"][0]["visibility"] == "acknowledged"
    pending, decision = return_with_findings(worker, contractor, "A104", [4, 9])
    assert pending["payable_paise"] == 0
    assert [flag["label"] for flag in evidence(worker)["discrepancies"]] == [
        "A104/04",
        "A104/09",
    ]
    assert [flag["label"] for flag in evidence(contractor)["discrepancies"]] == [
        "A104/04"
    ]
    assert command(worker, "antar dekho A104")["panel"] == "discrepancies"
    assert worker.get("/batches/A104").json()["payable_paise"] == 0
    approved = command(worker, "haan", decision)["batch"]
    assert approved["payable_paise"] == 184000
    draft = command(worker, "draft dispute review A104/09")
    command(worker, "haan", draft["review"])
    record = evidence(worker)["review_drafts"][0]
    assert record["flags"][0]["label"] == "A104/09"
    assert record["observations"][0]["notes"] == "Visible at handover"
    assert evidence(contractor)["review_drafts"] == []
    assert worker.get("/batches/A104").json() == contractor.get("/batches/A104").json()


def test_discrepancies_require_matching_condition_label_and_earlier_record(clients, monkeypatch):
    worker, contractor, _, _ = clients
    batch = acknowledged(worker, contractor)
    another = acknowledged(worker, contractor, "B205")
    upload(worker, batch, 4, "tear")
    upload(worker, batch, 7)
    upload(worker, another, 9)
    unlabelled = upload(worker, batch, None)["evidence"]
    pending, _ = return_with_findings(worker, contractor, "A104", [4, 9])
    # Simulate a clock correction after the contractor submits the return.
    monkeypatch.setattr("app.evidence.now", lambda: datetime(2026, 11, 21, tzinfo=timezone.utc))
    upload(worker, pending, 9)
    correction = command(worker, f"label evidence A104 {unlabelled['id']} as 04")
    command(worker, "haan", correction["review"])
    assert evidence(worker)["discrepancies"] == []
    assert evidence(worker, "B205")["discrepancies"] == []
    assert worker.get("/batches/A104").json()["payable_paise"] == 0
    assert (
        contractor.get(f"/batches/B205/evidence/{unlabelled['id']}/photo").status_code
        == 404
    )


def test_capture_validation_and_stale_evidence_acknowledgement(clients):
    worker, contractor, _, _ = clients
    batch = acknowledged(worker, contractor)
    upload(worker, batch, 26, status=422)
    upload(worker, batch, 4, image="bm90IGEgcmVhbCBwaG90bw==", status=422)
    photo = upload(worker, batch, 4)["evidence"]
    share = command(worker, "share evidence A104 04")
    command(worker, "haan", share["review"])
    seen = command(contractor, "acknowledge evidence A104 04")
    correct = command(worker, "label evidence A104 04 as 09")
    command(worker, "haan", correct["review"])
    command(contractor, "haan", seen["review"], status=404)
    assert evidence(contractor)["evidence"] == []
    assert evidence(worker)["evidence"][0]["label"] == "A104/09"
    assert worker.get(f"/batches/A104/evidence/{photo['id']}/photo").status_code == 200
    command(
        contractor,
        "return A104 accepted 24 rejected 1 reason stains; pieces 04,09 rejected stain",
        status=422,
    )
    command(
        contractor,
        "return A104 accepted 23 rejected 2 reason stains; pieces 04,04 rejected stain",
        status=422,
    )
    command(
        contractor,
        "return A104 accepted 24 rejected 1 reason stains; pieces 26 rejected stain",
        status=422,
    )
    prepare(
        contractor,
        batch,
        "return",
        {
            "accepted": 24,
            "rejected": 1,
            "reason": "stains",
            "findings": [{"piece": 9, "outcome": "rejected", "condition": "stain"}],
        },
    )


def test_repeated_reason_requires_three_prior_comparable_confirmed_returns(clients):
    worker, contractor, _, _ = clients
    for alias in ("B101", "B102"):
        acknowledged(worker, contractor, alias)
        _, review = return_with_findings(worker, contractor, alias, [4])
        command(worker, "haan", review)
    acknowledged(worker, contractor, "B103")
    _, review = return_with_findings(worker, contractor, "B103", [4])
    assert evidence(worker, "B103")["patterns"] == []
    command(worker, "haan", review)
    acknowledged(worker, contractor)
    return_with_findings(worker, contractor, "A104", [4])
    data = evidence(worker)
    assert [row["batch_id"] for row in data["rates"]] == ["B103", "B102", "B101"]
    assert data["patterns"] == [
        {"reason": "stain", "prior_batches": ["B101", "B102", "B103"]}
    ]
    assert evidence(contractor)["patterns"] == data["patterns"]
    assert not data["discrepancies"]
