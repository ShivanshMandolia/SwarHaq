from uuid import uuid4

from .test_phase2 import confirm, form


def acknowledged(worker, contractor, alias="A104"):
    batch = confirm(worker, form(worker, visibility="shared", alias=alias)).json()["batch"]
    reply = contractor.post(f"/batches/{alias}/acknowledge", json={
        "expected_version": batch["version"], "snapshot_hash": batch["snapshot_hash"],
        "decision": "acknowledged", "request_id": str(uuid4()),
    })
    assert reply.status_code == 200, reply.text
    return reply.json()


def command(client, text, review=None, *, key=None, thread="settlement-thread", status=200):
    request = {"text": text, "thread_id": thread, "request_id": key or str(uuid4())}
    if review:
        request["review_id"] = review["id"]
    reply = client.post("/voice/turn", json=request)
    assert reply.status_code == status, reply.text
    result = reply.json()
    assert set(result["guidance"]["text"]) == {"en", "hi"}
    return result


def prepare(client, batch, action, fields=None, status=200):
    reply = client.post(f"/batches/{batch['id']}/settlement/prepare", json={
        "expected_version": batch["version"], "thread_id": "settlement-thread",
        "request_id": str(uuid4()), "action": action, "fields": fields or {},
    })
    assert reply.status_code == status, reply.text
    return reply.json()


def test_guided_return_review_reads_back_each_amount_and_rework_instruction(clients):
    from .test_phase41 import turn

    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    steps = [
        ("review krna hai", "batch"), ("A104", "accepted"), ("19", "rework_count"),
        ("4", "rejected_count"), ("0", "disputed_count"), ("2", "rework_instruction"),
        ("rework instructions resew the borders", "reason"),
    ]
    for text, clarification in steps:
        result = turn(contractor, text, reply_language="en").json()
        assert result["conversation"]["clarification"] == clarification
        assert not result["confirmation_required"]
    result = turn(contractor, "reason uneven stitching", reply_language="en").json()
    review = result["review"]
    message = result["conversation"]["speech"]["details"]["en"]
    for value in ("1520 rupees", "320 rupees", "160 rupees", "resew the borders", "uneven stitching"):
        assert value in message
    assert review["return_fields"]["rejected"] == 0
    assert worker.get("/batches/A104").json()["settlement_pending"] is None
    assert turn(contractor, "haan", review_id=review["id"]).json()["batch"]["settlement_pending"] == "return"
    worker_preview = command(worker, "review return A104")["review"]
    assert "resew the borders" in worker_preview["guidance"]["details"]["en"]
    assert command(worker, "haan", worker_preview)["batch"]["payable_paise"] == 152000


def test_a104_wages_and_receipt(clients):
    worker, contractor, guest, _ = clients
    original = acknowledged(worker, contractor)
    unrelated = confirm(worker, form(worker, alias="B205")).json()["batch"]
    assert contractor.get("/batches/B205/timeline").status_code == 404
    assert guest.get("/batches/A104/timeline").status_code == 401
    assert worker.get("/batches/A104/receipt").status_code == 409
    settle = command(contractor, "wapasi A104 स्वीकृत 19 दोबारा 4 विवादित 2 कारण stains")
    assert "19" in settle["review"]["guidance"]["details"]["hi"]
    assert settle["batch"]["payable_paise"] == 0
    assert command(contractor, "nahi", settle["review"])["review"] is None
    assert worker.get("/batches/A104").json() == {
        k: v for k, v in original.items() if k != "guidance"
    }
    settle = command(contractor, "return A104 accepted 19, rework 4, disputed 2 reason stains")
    submitted = command(contractor, "haan", settle["review"])
    assert submitted["batch"]["settlement_pending"] == "return"
    assert submitted["batch"]["payable_paise"] == 0
    command(contractor, "review return A104", status=403)
    review = prepare(worker, submitted["batch"], "review")["review"]
    assert worker.get("/voice/threads/settlement-thread").json()["review"] == review
    accepted = command(worker, "haan", review)["batch"]
    for field, paise in {
        "potential_paise": 200000, "payable_paise": 152000, "balance_paise": 152000,
        "received_paise": 0, "rework_paise": 32000, "disputed_paise": 16000,
    }.items():
        assert accepted[field] == paise
    assert worker.get("/batches/A104").json() == contractor.get("/batches/A104").json()
    payment = prepare(contractor, accepted, "payment", {"amount_paise": 152000, "reference": "cash-1"})
    command(contractor, "haan", payment["review"])
    assert worker.get("/batches/A104/receipt").status_code == 409
    payment_review = command(worker, "review payment A104")["review"]
    key = str(uuid4())
    paid = command(worker, "haan", payment_review, key=key)
    assert command(worker, "haan", payment_review, key=key) == paid
    command(worker, "haan", payment_review, status=409)
    assert paid["batch"]["received_paise"] == 152000
    assert paid["batch"]["balance_paise"] == 0
    assert paid["batch"]["rework_paise"] == 32000
    assert paid["batch"]["disputed_paise"] == 16000
    assert worker.get("/batches/B205").json() == unrelated
    prepare(contractor, paid["batch"], "payment", {"amount_paise": 152000, "reference": "CASH-1"}, status=409)
    receipt = worker.get("/batches/A104/receipt").json()
    assert "1520" in receipt["text"]["en"] and "cash-1" not in receipt["text"]["en"]
    assert command(worker, "why A104")["panel"] == "timeline"
    assert command(worker, "balance A104")["panel"] == "settlement"
    assert command(worker, "receipt A104")["panel"] == "receipt"
    events = worker.get("/batches/A104/timeline").json()["events"]
    assert [e["type"] for e in events] == [
        "issue_recorded", "issue_acknowledged", "return_proposed", "return_confirmed",
        "payment_proposed", "payment_confirmed",
    ]


def test_invalid_stale_and_declined_proposals(clients):
    worker, contractor, _, _ = clients
    batch = acknowledged(worker, contractor)
    prepare(worker, batch, "return", {"accepted": 25}, status=403)
    prepare(contractor, batch, "return", {"accepted": 26}, status=422)
    prepare(contractor, batch, "return", {"accepted": 24, "rework": 1}, status=422)
    prepare(contractor, batch, "return", {"accepted": True}, status=422)
    prepare(contractor, batch, "payment", {"amount_paise": 1, "reference": "cash-1"}, status=422)
    assert "accepted" in command(contractor, "return A104")["response_text"]
    assert "whole-number" in command(contractor, "return A104 accepted 25.5")["response_text"]
    first = command(contractor, "return A104 accepted 25", thread="first-thread")["review"]
    other = command(contractor, "return A104 accepted 25", thread="other-thread")["review"]
    pending = command(contractor, "haan", first, thread="first-thread")["batch"]
    command(contractor, "haan", other, thread="other-thread", status=409)
    prepare(worker, batch, "review", status=409)
    review = prepare(worker, pending, "review")["review"]
    command(worker, "cancel", review)
    assert worker.get("/batches/A104").json()["settlement_pending"] == "return"
    review = prepare(worker, pending, "review")["review"]
    declined = command(worker, "nahi", review)["batch"]
    assert declined["payable_paise"] == 0 and declined["settlement_pending"] is None
    assert not declined["return_confirmed"]
    assert command(contractor, "return A104 accepted 25")["review"]
