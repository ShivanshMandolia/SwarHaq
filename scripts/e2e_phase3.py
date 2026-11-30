"""HTTP acceptance check on a fictional, acknowledged A104 from e2e_phase2.py."""

from uuid import uuid4

from e2e_phase2 import request
from smoke import session


def turn(client, text, review=None, *, key=None, expected=200):
    body = {"thread_id": "phase-3-rehearsal", "request_id": key or str(uuid4()), "text": text}
    if review:
        body["review_id"] = review["id"]
    return request(client, "/voice/turn", body, expected=expected)


def settle(worker, contractor):
    original = request(worker, "/batches/A104")
    assert original["acknowledgement"] == "acknowledged"
    assert original["return_confirmed"] is False
    unrelated = request(worker, "/batches/B205")
    turn(contractor, "return A104 accepted 26", expected=422)
    turn(worker, "return A104 accepted 25", expected=403)
    draft = turn(contractor, "wapasi A104 accepted 19 rework 4 disputed 2 reason stains")
    turn(contractor, "nahi", draft["review"])
    draft = turn(contractor, "return A104 accepted 19 rework 4 disputed 2 reason stains")
    assert turn(contractor, "haan", draft["review"])["batch"]["payable_paise"] == 0
    review = turn(worker, "review return A104")["review"]
    accepted = turn(worker, "haan", review)["batch"]
    assert accepted["potential_paise"] == 200000
    assert accepted["payable_paise"] == accepted["balance_paise"] == 152000
    assert (accepted["rework_paise"], accepted["disputed_paise"]) == (32000, 16000)
    draft = turn(contractor, "payment A104 1520 reference DEMO-1")
    assert turn(contractor, "haan", draft["review"])["batch"]["received_paise"] == 0
    review = turn(worker, "review payment A104")["review"]
    key = str(uuid4())
    paid = turn(worker, "haan", review, key=key)
    assert turn(worker, "haan", review, key=key) == paid
    assert paid["batch"]["received_paise"] == 152000 and paid["batch"]["balance_paise"] == 0
    assert (paid["batch"]["rework_paise"], paid["batch"]["disputed_paise"]) == (32000, 16000)
    turn(contractor, "payment A104 1520 reference demo-1", expected=409)
    assert request(worker, "/batches/B205") == unrelated
    assert request(worker, "/batches/A104") == request(contractor, "/batches/A104")
    assert "1520 rupees" in request(worker, "/batches/A104/receipt")["text"]["en"]
    assert turn(worker, "why A104")["panel"] == "timeline"
    assert [e["type"] for e in request(worker, "/batches/A104/timeline")["events"]][-4:] == [
        "return_proposed", "return_confirmed", "payment_proposed", "payment_confirmed",
    ]


if __name__ == "__main__":
    settle(session("worker", "WorkerDemo123!"), session("contractor", "ContractorDemo123!"))
    print("PASS: A104 confirmed pay, separate receipt, unchanged rework/dispute, isolation and timeline")
