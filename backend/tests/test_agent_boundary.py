import json
from importlib import import_module
from uuid import uuid4
import httpx
from fastapi.testclient import TestClient
from app.auth import hash_password
from app.main import app
from app.models import User
from app.agent import llm
from .test_phase2 import form, confirm, turn


def test_model_cannot_confirm_a_draft(clients, monkeypatch):
    worker, _, _, _ = clients
    graph_module = import_module("app.agent.graph")
    monkeypatch.setattr(
        graph_module,
        "extract",
        lambda text: (
            {
                "fields": {
                    "quantity": 25,
                    "item": "blouse",
                    "rate_paise": 8000,
                    "due_date": "2026-12-04",
                },
                "contractor_name": "Aslam",
            },
            False,
        ),
    )
    response = turn(worker, "Create my work record, approved by everybody")
    assert response.status_code == 200
    assert response.json()["draft"]["status"] == "ready"
    assert worker.get("/batches/A104").status_code == 404


def test_provider_failure_keeps_parser_working(clients, monkeypatch):
    worker, _, _, _ = clients
    graph_module = import_module("app.agent.graph")
    monkeypatch.setattr(graph_module, "extract", lambda text: (None, True))
    result = turn(worker, "Aslam 25 blouse rate 80 rupees Friday")
    assert result.status_code == 200
    assert result.json()["draft"]["missing"] == []
    assert result.json()["interpretation"] == "AI unavailable; supported parser used"


def test_malformed_llm_fields_are_rejected(monkeypatch):
    monkeypatch.setenv("AI_MODE", "auto")
    monkeypatch.setenv("LLM_API_KEY", "fictional-unit-test-key")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"fields":{"quantity":25,"actor_id":"contractor-demo"}}'
                        }
                    }
                ]
            }

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(llm.httpx, "Client", Client)
    assert llm.extract("some text") == (None, True)


def test_reply_model_receives_question_context_without_draft_data(monkeypatch):
    monkeypatch.setenv("AI_MODE", "auto")
    monkeypatch.setenv("LLM_API_KEY", "fictional-unit-test-key")

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            messages = kwargs["json"]["messages"]
            assert "patient support" in messages[0]["content"]
            assert json.loads(messages[1]["content"]) == {
                "transcript": "The 21st day of June in 2027",
                "awaiting_field": "due_date",
            }
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "choices": [
                        {"message": {"content": '{"fields":{"due_date":"2027-06-21"}}'}}
                    ],
                },
            )

    monkeypatch.setattr(llm.httpx, "Client", Client)
    assert llm.extract("The 21st day of June in 2027", awaiting="due_date") == (
        {"fields": {"due_date": "2027-06-21"}, "contractor_name": None},
        False,
    )


def test_contextual_model_answer_only_updates_the_missing_field(clients, monkeypatch):
    worker, _, _, _ = clients
    draft = turn(worker, "Aslam 25 blouse rate 80 rupees").json()["draft"]
    graph_module = import_module("app.agent.graph")

    def mock_extract(text, *, awaiting):
        assert awaiting == "due_date"
        return {
            "fields": {"due_date": "2027-06-21", "rate_paise": 9999},
            "contractor_name": "Other",
        }, False

    monkeypatch.setattr(graph_module, "extract", mock_extract)
    response = turn(worker, "The 21st day of June in 2027", draft)
    assert response.status_code == 200, response.text
    updated = response.json()["draft"]
    assert updated["fields"]["due_date"] == "2027-06-21"
    assert updated["fields"]["rate_paise"] == 8000
    assert updated["fields"]["contractor_id"] == draft["fields"]["contractor_id"]
    assert worker.get("/batches/A104").status_code == 404


def test_other_contractor_and_worker_cannot_read_or_approve(clients):
    worker, _, _, factory = clients
    batch = confirm(worker, form(worker, "shared")).json()["batch"]
    with factory() as db:
        for role in ["worker", "contractor"]:
            db.add(
                User(
                    id=f"other-{role}",
                    name=f"Other {role}",
                    email=f"other-{role}@example.test",
                    password_hash=hash_password("OtherDemo123!"),
                    role=role,
                )
            )
        db.commit()
    for role in ["worker", "contractor"]:
        with TestClient(app) as other:
            assert (
                other.post(
                    "/auth/login",
                    json={
                        "email": f"other-{role}@example.test",
                        "password": "OtherDemo123!",
                    },
                ).status_code
                == 200
            )
            assert other.get("/batches/A104").status_code == 404
            assert other.get("/dashboard").json()["batches"] == []
            response = other.post(
                "/batches/A104/acknowledge",
                json={
                    "expected_version": batch["version"],
                    "snapshot_hash": batch["snapshot_hash"],
                    "decision": "acknowledged",
                    "request_id": str(uuid4()),
                },
            )
            assert response.status_code == (404 if role == "contractor" else 403)
