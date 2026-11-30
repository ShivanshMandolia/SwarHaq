from sqlalchemy import func, select
from app.models import Batch, User
from seed import seed


def test_demo_roles_and_private_filter(clients):
    worker, contractor, guest, _ = clients
    assert worker.get("/auth/me").json()["role"] == "worker"
    assert contractor.get("/auth/me").json()["role"] == "contractor"
    assert guest.get("/dashboard").status_code == 401
    assert {b["id"] for b in worker.get("/batches").json()} == {"S001", "S002"}
    assert {b["id"] for b in contractor.get("/batches").json()} == {"S001"}
    assert contractor.get("/batches/S002").status_code == 404
    assert (
        contractor.get("/batches/DOES-NOT-EXIST").json()
        == contractor.get("/batches/S002").json()
    )


def test_projection_and_persistence(clients):
    worker, contractor, _, factory = clients
    a = worker.get("/dashboard").json()
    b = contractor.get("/dashboard").json()
    assert a["totals"]["potential_paise"] == 270000
    assert b["totals"]["potential_paise"] == 150000
    for view in [a, b]:
        assert view["totals"]["payable_paise"] == 112500
        assert view["totals"]["received_paise"] == 75000
        assert view["totals"]["balance_paise"] == 37500
    assert worker.get("/dashboard").json() == a
    with factory() as db:
        seed(db)
        assert db.scalar(select(func.count()).select_from(Batch)) == 2
        assert db.scalar(select(func.count()).select_from(User)) == 2


def test_auth_logout_and_csrf(clients):
    worker, _, guest, _ = clients
    assert (
        guest.post(
            "/auth/login", json={"email": "worker@swarhaq.demo", "password": "bad"}
        ).status_code
        == 401
    )
    assert (
        worker.post(
            "/auth/logout", headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert worker.post("/auth/logout").status_code == 200
    assert worker.get("/auth/me").status_code == 401


def test_registry_is_honest(clients):
    worker, _, _, _ = clients
    data = worker.get("/capabilities").json()
    assert data["ai_status"] == "disabled"
    assert data["gemini"]["provider"] == "gemini"
    by_id = {f["id"]: f["status"] for f in data["features"]}
    assert by_id["returns"] == "Working"
    assert by_id["rework"] == "Pending · Phase 5"
