from datetime import date
from uuid import uuid4
from sqlalchemy import func, select
from app.models import Batch, Event
from app.agent.parser import parse


def turn(client, text, draft=None, thread="test-thread", request_id=None):
    payload = {
        "text": text,
        "thread_id": thread,
        "request_id": request_id or str(uuid4()),
    }
    if draft:
        payload.update(draft_id=draft["id"], expected_version=draft["version"])
    return client.post("/voice/turn", json=payload)


def form(client, visibility="private", alias="A104", **changes):
    fields = {
        "batch_id": alias,
        "contractor_id": "contractor-demo",
        "item": "blouse",
        "quantity": 25,
        "rate_paise": 8000,
        "due_date": "2026-12-04",
        "visibility": visibility,
        **changes,
    }
    response = client.post(
        "/drafts", json={"fields": fields, "request_id": str(uuid4())}
    )
    assert response.status_code == 200, response.text
    return response.json()["draft"]


def confirm(client, draft, decision="yes", request_id=None):
    return client.post(
        f"/drafts/{draft['id']}/confirm",
        json={
            "decision": decision,
            "expected_version": draft["version"],
            "request_id": request_id or str(uuid4()),
        },
    )


def test_a104_and_b205_voice_creation(clients):
    worker, contractor, _, _ = clients
    a = turn(
        worker,
        "Aslam bhai ne 25 blouse diye hain, ek piece ke 80 rupaye, Friday tak. Share batch A104.",
    )
    assert a.status_code == 200, a.text
    d = a.json()["draft"]
    assert d["fields"]["quantity"] == 25
    assert d["fields"]["rate_paise"] == 8000
    assert d["potential_paise"] == 200000 and d["missing"] == []
    assert worker.get("/batches/A104").status_code == 404
    saved = turn(worker, "haan", d)
    assert saved.status_code == 200, saved.text
    assert saved.json()["batch"]["acknowledgement"] == "pending"
    assert saved.json()["batch"]["payable_paise"] == 0
    b = turn(
        worker,
        "New batch B205 Aslam 10 pieces rate 100 rupees Friday private item blouse",
    ).json()["draft"]
    assert turn(worker, "yes", b).status_code == 200
    assert worker.get("/batches/B205").json()["potential_paise"] == 100000
    assert contractor.get("/batches/B205").status_code == 404
    assert worker.get("/batches/A104").json()["quantity"] == 25


def test_missing_fields_and_context(clients):
    worker, _, _, _ = clients
    d = turn(worker, "Aslam 25 blouse Friday").json()["draft"]
    assert d["missing"] == ["rate_paise"]
    d = turn(worker, "80", d).json()["draft"]
    assert d["missing"] == []
    assert d["fields"]["quantity"] == 25 and d["fields"]["rate_paise"] == 8000
    recovered = worker.get("/voice/threads/test-thread").json()["draft"]
    assert recovered == d
    # A name-only clarification goes through reference resolution.
    e = turn(
        worker, "New batch 10 blouse rate 100 rupees Friday", thread="second-thread"
    ).json()["draft"]
    assert e["missing"] == ["contractor_id"]
    assert (
        turn(worker, "Aslam", e, thread="second-thread").json()["draft"]["missing"]
        == []
    )


def test_spoken_hindi_and_hinglish_dates_answer_the_deadline_question(clients):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees").json()["draft"]
    assert draft["missing"] == ["due_date"]
    answer = turn(worker, "ikkis June 2027", draft)
    assert answer.status_code == 200, answer.text
    draft = answer.json()["draft"]
    assert draft["fields"]["due_date"] == "2027-06-21"
    assert draft["missing"] == []
    assert "जून" in answer.json()["guidance"]["details"]["hi"]
    revised = turn(worker, "नहीं, इक्कीस जुलाई २०२७ तक", draft)
    assert revised.status_code == 200, revised.text
    assert revised.json()["draft"]["fields"]["due_date"] == "2027-07-21"
    assert worker.get("/batches/A104").status_code == 404


def test_deadline_clarification_is_specific_and_keeps_draft_unchanged(clients):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees").json()["draft"]
    for reply, expected in [
        ("ikkis June", "with the year"),
        ("31 June 2027", "doesn't exist"),
        ("21 June 2027 or July 2, 2027", "one date"),
        ("I need to check my calendar", "When is the work due?"),
    ]:
        answer = turn(worker, reply, draft)
        assert answer.status_code == 200, answer.text
        assert expected in answer.json()["guidance"]["text"]["en"]
        assert answer.json()["draft"] == draft


def test_spoken_date_forms_and_notes_do_not_interfere():
    for transcript, expected in [
        ("June 21st, 2027", "2027-06-21"),
        ("twenty-first of June 2027", "2027-06-21"),
        ("twenty one June 2027", "2027-06-21"),
        ("21 जून २०२७", "2027-06-21"),
        ("Aslam 25 blouse rate 80 due ikkis June 2027", "2027-06-21"),
    ]:
        assert parse(transcript, missing="due_date")["fields"]["due_date"] == expected
    assert parse("notes: material received on 21 June 2027")["fields"] == {
        "material_notes": "material received on 21 June 2027",
    }


def test_no_pauses_without_committing(clients):
    worker, _, _, _ = clients
    d = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]
    no = turn(worker, "nahi", d).json()["draft"]
    assert no["status"] == "paused"
    assert worker.get("/batches/A104").status_code == 404
    assert turn(worker, "haan", no).status_code == 409
    revised = turn(worker, "quantity 25", no).json()["draft"]
    assert turn(worker, "haan", revised).status_code == 200


def test_quantity_rate_and_date_correction_stales_old_approval(clients):
    worker, _, _, _ = clients
    d = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]
    corrected = turn(worker, "nahi, quantity 19 rate 90 due 2026-12-10", d).json()[
        "draft"
    ]
    assert corrected["fields"]["quantity"] == 19
    assert corrected["fields"]["rate_paise"] == 9000
    assert corrected["fields"]["due_date"] == "2026-12-10"
    assert worker.get("/batches/A104").status_code == 404
    assert turn(worker, "haan", d).status_code == 409
    result = turn(worker, "haan", corrected)
    assert result.status_code == 200, result.text
    assert result.json()["batch"]["potential_paise"] == 171000


def test_confirmation_is_bound_to_actor_id_and_version(clients):
    worker, contractor, guest, _ = clients
    d = form(worker)
    assert contractor.get(f"/drafts/{d['id']}").status_code == 404
    assert confirm(contractor, d).status_code == 403
    assert confirm(guest, d).status_code == 401
    correction = worker.patch(
        f"/drafts/{d['id']}",
        json={
            "fields": {"quantity": 30},
            "expected_version": d["version"],
            "request_id": str(uuid4()),
        },
    ).json()["draft"]
    assert confirm(worker, d).status_code == 409
    assert confirm(worker, correction).status_code == 200
    assert confirm(worker, correction).status_code == 409


def test_duplicate_turn_and_commit_replay(clients):
    worker, _, _, factory = clients
    request_id = str(uuid4())
    a = turn(worker, "Aslam 25 blouse rate 80 rupees Friday", request_id=request_id)
    b = turn(worker, "Aslam 25 blouse rate 80 rupees Friday", request_id=request_id)
    assert a.json() == b.json()
    assert turn(worker, "Aslam 10 blouse", request_id=request_id).status_code == 409
    d = a.json()["draft"]
    confirm_id = str(uuid4())
    x = turn(worker, "haan", d, request_id=confirm_id)
    y = turn(worker, "haan", d, request_id=confirm_id)
    assert x.status_code == 200 and x.json() == y.json()
    with factory() as db:
        assert (
            db.scalar(select(func.count()).select_from(Batch).where(Batch.id == "A104"))
            == 1
        )
        assert (
            db.scalar(
                select(func.count()).select_from(Event).where(Event.batch_id == "A104")
            )
            == 1
        )


def test_private_share_decline_and_snapshot_checks(clients):
    worker, contractor, _, _ = clients
    saved = confirm(worker, form(worker)).json()["batch"]
    assert contractor.get("/batches/A104").status_code == 404
    shared = worker.post(
        "/batches/A104/share",
        json={"expected_version": saved["version"], "request_id": str(uuid4())},
    ).json()
    assert shared["acknowledgement"] == "pending"
    assert any(b["id"] == "A104" for b in contractor.get("/pending").json())
    payload = {
        "expected_version": shared["version"],
        "snapshot_hash": shared["snapshot_hash"],
        "decision": "declined",
        "request_id": str(uuid4()),
    }
    assert (
        contractor.post(
            "/batches/A104/acknowledge", json={**payload, "snapshot_hash": "0" * 64}
        ).status_code
        == 409
    )
    assert (
        contractor.post(
            "/batches/A104/acknowledge", json={**payload, "expected_version": 1}
        ).status_code
        == 409
    )
    declined = contractor.post("/batches/A104/acknowledge", json=payload)
    assert declined.status_code == 200, declined.text
    assert declined.json()["acknowledgement"] == "declined"
    assert worker.get("/batches/A104").json()["quantity"] == 25
    assert all(b["id"] != "A104" for b in contractor.get("/pending").json())
    assert worker.get("/batches/A104").json()["payable_paise"] == 0


def test_separate_contractor_acknowledgement_and_permissions(clients):
    worker, contractor, _, _ = clients
    b = confirm(worker, form(worker, "shared")).json()["batch"]
    payload = {
        "expected_version": b["version"],
        "snapshot_hash": b["snapshot_hash"],
        "decision": "acknowledged",
        "request_id": str(uuid4()),
    }
    assert worker.post("/batches/A104/acknowledge", json=payload).status_code == 403
    turn(worker, "Aslam approved A104")
    assert worker.get("/batches/A104").json()["acknowledgement"] == "pending"
    result = contractor.post("/batches/A104/acknowledge", json=payload)
    assert result.status_code == 200
    assert result.json()["acknowledgement"] == "acknowledged"
    assert result.json()["payable_paise"] == 0
    assert (
        contractor.post("/batches/A104/acknowledge", json=payload).json()
        == result.json()
    )
    assert (
        contractor.post(
            "/drafts", json={"fields": {}, "request_id": str(uuid4())}
        ).status_code
        == 403
    )


def test_cancel_and_no_draft_yes_are_safe(clients):
    worker, _, _, _ = clients
    assert turn(worker, "haan").status_code == 409
    d = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]
    assert turn(worker, "cancel", d).json()["draft"]["status"] == "cancelled"
    assert turn(worker, "haan", d).status_code == 409
    assert worker.get("/batches/A104").status_code == 404


def test_validation_and_fractional_paise(clients):
    worker, _, _, _ = clients
    for quantity, rate in [(0, 8000), (-1, 8000), (25, 0), (25, 80.5), (True, 8000)]:
        result = worker.post(
            "/drafts",
            json={
                "fields": {"quantity": quantity, "rate_paise": rate},
                "request_id": str(uuid4()),
            },
        )
        assert result.status_code == 422
    d = turn(worker, "Aslam 10 blouse rate 80.25 rupees Friday").json()["draft"]
    assert d["fields"]["rate_paise"] == 8025
    assert turn(worker, "haan", d).json()["batch"]["potential_paise"] == 80250


def test_hindi_parser_and_fixed_date():
    p = parse("अस्लम ने पच्चीस ब्लाउज दिए अस्सी रुपये शुक्रवार तक", today=date(2026, 11, 30))
    assert p["fields"]["quantity"] == 25 and p["fields"]["rate_paise"] == 8000
    assert p["fields"]["due_date"] == "2026-12-04"
    assert parse("हाँ")["intent"] == "confirm"
    assert parse("नहीं")["intent"] == "deny"
    assert parse("25.5 pieces")["intent"] == "invalid"


def test_query_is_scoped(clients):
    worker, contractor, _, _ = clients
    assert "outstanding" in turn(worker, "mera hisaab dikhao").json()["response_text"]
    assert turn(contractor, "show S002").status_code == 404
    assert turn(worker, "show S001").json()["batch"]["id"] == "S001"
