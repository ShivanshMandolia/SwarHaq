"""Phase 2 HTTP rehearsal for a fresh isolated Compose database.

Creates fictional A104/B205. Refuses to overwrite existing records.
Use --verify after restarting the same isolated database to check persistence.
"""

import json
import sys
import urllib.error
import urllib.request
from uuid import uuid4
from smoke import BASE, session


def request(client, path, body=None, method=None, expected=200):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + "/api" + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with client.open(req, timeout=30) as response:
            result = json.load(response)
            assert response.status == expected
            return result
    except urllib.error.HTTPError as error:
        if error.code != expected:
            raise AssertionError(
                f"{path}: expected {expected}, got {error.code}: {error.read().decode()}"
            ) from error
        return None


def run():
    worker, contractor = session("worker", "WorkerDemo123!"), session(
        "contractor", "ContractorDemo123!"
    )

    def turn(text, draft=None, key=None):
        return request(
            worker,
            "/voice/turn",
            {
                "text": text,
                "thread_id": "http-rehearsal",
                "request_id": key or str(uuid4()),
                **(
                    {"draft_id": draft["id"], "expected_version": draft["version"]}
                    if draft
                    else {}
                ),
            },
        )

    if "--verify" not in sys.argv:
        for alias in ["A104", "B205"]:
            request(worker, f"/batches/{alias}", expected=404)
        draft = turn(
            "Aslam bhai ne 25 blouse diye, 80 rupaye ek piece, Friday tak. Share batch A104."
        )["draft"]
        assert draft["potential_paise"] == 200000
        request(worker, "/batches/A104", expected=404)
        paused = turn("nahi", draft)["draft"]
        request(worker, "/batches/A104", expected=404)
        revised = turn("quantity 25 rate 80", paused)["draft"]
        request(
            worker,
            "/voice/turn",
            {
                "text": "haan",
                "thread_id": "http-rehearsal",
                "request_id": str(uuid4()),
                "draft_id": draft["id"],
                "expected_version": draft["version"],
            },
            expected=409,
        )
        key = str(uuid4())
        saved = turn("haan", revised, key)
        assert turn("haan", revised, key) == saved
        a = saved["batch"]
        draft = turn("New batch B205 Aslam 10 blouse rate 100 rupees Friday private")[
            "draft"
        ]
        b = turn("haan", draft)["batch"]
        request(contractor, "/batches/B205", expected=404)
        assert request(worker, "/batches/A104")["quantity"] == 25
        b = request(
            worker,
            "/batches/B205/share",
            {"expected_version": b["version"], "request_id": str(uuid4())},
        )
        request(
            contractor,
            "/batches/B205/acknowledge",
            {
                "expected_version": b["version"],
                "snapshot_hash": b["snapshot_hash"],
                "decision": "declined",
                "request_id": str(uuid4()),
            },
        )
        request(
            contractor,
            "/batches/A104/acknowledge",
            {
                "expected_version": a["version"],
                "snapshot_hash": a["snapshot_hash"],
                "decision": "acknowledged",
                "request_id": str(uuid4()),
            },
        )
        request(
            contractor,
            "/batches/A104/acknowledge",
            {
                "expected_version": a["version"],
                "snapshot_hash": a["snapshot_hash"],
                "decision": "declined",
                "request_id": str(uuid4()),
            },
            expected=409,
        )
    for alias, quantity, rate, acknowledgement in [
        ("A104", 25, 8000, "acknowledged"),
        ("B205", 10, 10000, "declined"),
    ]:
        batch = request(worker, f"/batches/{alias}")
        assert (batch["quantity"], batch["rate_paise"], batch["acknowledgement"]) == (
            quantity,
            rate,
            acknowledgement,
        )
        assert batch["potential_paise"] == quantity * rate
        assert (
            batch["payable_paise"]
            == batch["received_paise"]
            == batch["balance_paise"]
            == 0
        )
    request(contractor, "/batches/S002", expected=404)
    assert request(worker, "/dashboard")["totals"]["payable_paise"] == 112500
    print(
        "PASS: A104/B205, no/yes, corrections, stale denial, replay, private access, share, refusal, independent acknowledgement and persistence"
    )


if __name__ == "__main__":
    run()
