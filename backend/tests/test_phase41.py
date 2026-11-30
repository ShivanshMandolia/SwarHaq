from uuid import uuid4

from app.agent import llm
from app.agent.intent import PhotoAnswer, Proposal

from .test_phase3 import acknowledged, command


def turn(client, text, **kwargs):
    # Local-only commands intentionally defer speech until the browser reports an outcome.
    return client.post(
        "/voice/turn",
        json={
            "text": text,
            "thread_id": "phase41-test",
            "request_id": str(uuid4()),
            **kwargs,
        },
    )


def test_navigation_and_allowlisted_actions(clients):
    worker, contractor, guest, _ = clients
    batch = acknowledged(worker, contractor)
    assert turn(worker, "open batch A104").json()["batch"]["id"] == batch["id"]
    assert turn(worker, "earnings").json()["navigation"] == "money"
    assert turn(worker, "list batches").json()["navigation"] == "work"
    assert turn(worker, "go back").json()["navigation"] == "back"
    assert turn(worker, "open new batch").json()["navigation"] == "new"
    assert turn(contractor, "open new batch").status_code == 404
    assert turn(worker, "language Hindi").json()["client_action"] == {
        "type": "language",
        "language": "hi",
    }
    assert turn(worker, "विवरण सुनें").json()["client_action"] == {"type": "read_details"}
    assert turn(worker, "phir sunao").json()["client_action"] == {"type": "replay"}
    assert turn(worker, "language Klingon").json().get("client_action") is None
    assert turn(guest, "open camera A104").status_code == 401


def test_camera_actions_scope_and_defer_success_to_the_browser(clients):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    missing_batch = turn(worker, "photo kheeche").json()
    assert missing_batch["conversation"]["clarification"] == "batch"
    assert "client_action" not in missing_batch
    assert turn(worker, "A104").json()["client_action"] == {
        "type": "camera_capture", "batch_id": "A104",
    }
    reply = turn(worker, "कैमरा खोलो A104").json()
    assert reply["panel"] == "capture"
    assert reply["client_action"] == {"type": "camera_open", "batch_id": "A104"}
    assert "guidance" not in reply
    assert turn(contractor, "open camera A104").status_code == 403
    assert turn(worker, "open camera MISSING").status_code == 404
    assert turn(contractor, "take a photo A104").status_code == 403
    assert turn(worker, "take a photo batch MISSING").status_code == 404
    for phrase in ("फोटो खींचो", "तस्वीर खींचिए।", "Photo kheecho na", "Please take a photograph", "click a photo A104"):
        capture = turn(worker, phrase, voice_input="wispr").json()
        assert capture["panel"] == "capture"
        assert capture["client_action"] == {"type": "camera_capture", "batch_id": "A104"}
        assert "guidance" not in capture
    assert "client_action" not in turn(worker, "Don't take a photo").json()
    assert turn(worker, "close camera").json()["client_action"] == {
        "type": "camera_close"
    }
    photo = turn(worker, "फ़ोटो सहेजो पीस ०४ हालत दाग नोट: already visible").json()
    assert photo["client_action"] == {
        "type": "photo_save",
        "piece": 4,
        "condition": "stain",
        "notes": "already visible",
    }
    assert "guidance" not in photo
    assert turn(worker, "save photo piece 04").json().get("client_action") is None
    assert worker.get("/batches/A104/evidence").json()["evidence"] == []


def test_whatsapp_is_a_local_action_only_with_a_confirmed_receipt(clients):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    assert turn(worker, "prepare WhatsApp A104").status_code == 409
    proposal = command(contractor, "return A104 accepted 25")["review"]
    command(contractor, "haan", proposal)
    review = command(worker, "review return A104")["review"]
    command(worker, "haan", review)
    payment = command(contractor, "payment A104 2000 reference PHASE41")["review"]
    command(contractor, "haan", payment)
    assert turn(worker, "prepare WhatsApp A104").status_code == 409
    receipt = command(worker, "review payment A104")["review"]
    command(worker, "haan", receipt)
    result = turn(worker, "prepare WhatsApp A104").json()
    assert result["client_action"] == {"type": "whatsapp_prepare", "batch_id": "A104"}
    assert result["panel"] == "receipt"
    assert "url" not in result


def test_guided_photo_answers_carry_the_current_step_and_never_upload(clients, monkeypatch):
    worker, contractor, _, _ = clients
    acknowledged(worker, contractor)
    scope = {"batch_panel": "capture", "selected_batch": "A104", "voice_input": "wispr"}

    def say(text, stage, client=worker, **overrides):
        step = {"token": str(uuid4()), "stage": stage}
        response = turn(client, text, photo_step=step, **{**scope, **overrides})
        action = response.json().get("client_action")
        if action:
            assert action["type"] == "photo_step" and action["batch_id"] == "A104"
            assert action["stage"] == stage and action["token"] == step["token"]
        return response

    assert say("do photo", "count").json()["client_action"]["count"] == 2
    assert "client_action" not in say("21", "count").json()
    assert say("piece 04", "label").json()["client_action"]["piece"] == 4
    assert say("nauve", "label").json()["client_action"]["piece"] == 9
    assert say("This is for the fourth blouse in the bundle", "label").json()["client_action"]["piece"] == 4
    assert "client_action" not in say("26", "label").json()
    assert say("skip label", "label").json()["client_action"]["piece"] is None
    assert say("daag hain", "condition").json()["client_action"]["condition"] == "stain"
    assert say("Kapde pe daag laga hai", "condition").json()["client_action"]["condition"] == "stain"
    assert "client_action" not in say("haan", "condition").json()
    assert say("haan", "review").json()["client_action"]["readback"] is True
    assert say("save photo", "review", heard_review=True).json()["client_action"]["approve"] is True
    assert say("cancel", "condition").json()["client_action"]["finish"] is True
    assert say("2", "count", client=contractor).status_code == 403
    assert say("2", "count", selected_batch="ZZ999").status_code == 404

    def interpret(context):
        assert context["photo_step"] == "condition"
        return Proposal(tool="query"), "active"

    def extract(stage, text):
        assert stage == "condition"
        return PhotoAnswer(condition="tear" if "rip" in text else None), "active"

    monkeypatch.setattr(llm, "configuration", lambda: "configured")
    monkeypatch.setattr(llm, "interpret", interpret)
    monkeypatch.setattr(llm, "interpret_photo_answer", extract)
    assert say("the fabric has a rip near the hem", "condition").json()["client_action"]["condition"] == "tear"
    assert say("what are my wages?", "condition").json()["navigation"] == "money"
    assert worker.get("/batches/A104/evidence").json()["evidence"] == []
