from .test_phase3 import acknowledged, command


def turn(client, text, **kwargs):
    # Local-only commands intentionally defer speech until the browser reports an outcome.
    from uuid import uuid4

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
    reply = turn(worker, "कैमरा खोलो A104").json()
    assert reply["panel"] == "capture"
    assert reply["client_action"] == {"type": "camera_open", "batch_id": "A104"}
    assert "guidance" not in reply
    assert turn(contractor, "open camera A104").status_code == 403
    assert turn(worker, "open camera MISSING").status_code == 404
    assert turn(worker, "फोटो खींचो").json()["client_action"] == {
        "type": "camera_capture"
    }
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
