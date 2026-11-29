import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from .test_phase2 import form, confirm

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
