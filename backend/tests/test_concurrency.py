import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from .test_phase2 import form, confirm
from .test_phase41 import turn

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Real PostgreSQL row-lock test; run with TEST_DATABASE_URL",
)


def test_concurrent_confirmation_replays_once(clients):
    worker, _, _, _ = clients
    draft = form(worker)
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: confirm(worker, draft, request_id=key), range(2))
        )
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    assert worker.get("/batches/A104").json()["potential_paise"] == 200000


def test_competing_acknowledgements_one_wins(clients):
    worker, contractor, _, _ = clients
    batch = confirm(worker, form(worker, "shared")).json()["batch"]

    def submit(decision):
        return contractor.post(
            "/batches/A104/acknowledge",
            json={
                "decision": decision,
                "expected_version": batch["version"],
                "snapshot_hash": batch["snapshot_hash"],
                "request_id": str(uuid4()),
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ["acknowledged", "declined"]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert worker.get("/batches/A104").json()["version"] == 2


def test_spoken_confirmation_and_button_can_commit_only_once(clients):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees Friday").json()["draft"]

    def speak():
        return turn(
            worker, "ji kar dijiye", draft_id=draft["id"], expected_version=draft["version"],
            voice_input="live", auto_submitted=True, heard_review=True,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        spoken = pool.submit(speak)
        clicked = pool.submit(confirm, worker, draft)
        statuses = [spoken.result().status_code, clicked.result().status_code]
    assert sorted(statuses) == [200, 409]
    assert worker.get("/batches/A104").json()["potential_paise"] == 200000
