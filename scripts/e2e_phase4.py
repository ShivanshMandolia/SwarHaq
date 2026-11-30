"""HTTP MVP demo on an acknowledged A104 in a fresh isolated Compose stack."""

import base64
import struct
import sys
import zlib
from uuid import uuid4

from e2e_phase2 import request
from e2e_phase3 import turn
from smoke import BASE, session


def fictional_photo():
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    # A fictional tan swatch with a darker mark in the middle.
    scanlines = b"".join(
        b"\x00"
        + b"".join(
            bytes(
                (136, 85, 51)
                if (x - 45) ** 2 + (y - 26) ** 2 < 125
                else (232, 206, 175)
            )
            for x in range(96)
        )
        for y in range(64)
    )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 96, 64, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(scanlines))
        + chunk(b"IEND", b"")
    )


def verify(worker, contractor):
    state = request(worker, "/batches/A104/evidence")
    assert [item["label"] for item in state["discrepancies"]] == ["A104/04", "A104/09"]
    hidden = next(item for item in state["evidence"] if item["label"] == "A104/09")
    shared = next(item for item in state["evidence"] if item["label"] == "A104/04")
    for row in (hidden, shared):
        path = f"/batches/A104/evidence/{row['id']}/photo"
        with worker.open(BASE + "/api" + path, timeout=30) as response:
            assert response.headers.get_content_type() == "image/jpeg"
            assert response.read().startswith(b"\xff\xd8")
    request(contractor, f"/batches/A104/evidence/{hidden['id']}/photo", expected=404)
    with contractor.open(
        BASE + f"/api/batches/A104/evidence/{shared['id']}/photo", timeout=30
    ) as response:
        assert response.read().startswith(b"\xff\xd8")
    assert len(state["review_drafts"]) == 1
    assert request(contractor, "/batches/A104/evidence")["review_drafts"] == []
    both = request(worker, "/batches/A104")
    assert both == request(contractor, "/batches/A104")
    assert (both["payable_paise"], both["received_paise"], both["balance_paise"]) == (
        152000,
        152000,
        0,
    )
    assert (both["rework_paise"], both["rejected_paise"], both["disputed_paise"]) == (
        32000,
        0,
        16000,
    )


def run(worker, contractor):
    batch = request(worker, "/batches/A104")
    unrelated = request(worker, "/batches/B205")
    assert batch["acknowledgement"] == "acknowledged" and not batch["return_confirmed"]
    assert turn(worker, "photo lo A104")["panel"] == "capture"
    for piece in (4, 9, 12):
        request(
            worker,
            "/batches/A104/evidence",
            {
                "request_id": str(uuid4()),
                "expected_version": batch["version"],
                "image_base64": base64.b64encode(fictional_photo()).decode(),
                "piece": piece,
                "condition": "stain",
                "notes": "Fictional handover stain",
            },
        )
    assert not request(contractor, "/batches/A104/evidence")["evidence"]
    share = turn(worker, "share evidence A104/04")["review"]
    turn(worker, "haan", share)
    ack = turn(contractor, "acknowledge evidence A104/04")["review"]
    turn(contractor, "haan", ack)
    proposal = turn(
        contractor,
        "return A104 accepted 19 rework 4 disputed 2 reason stains; pieces 04,09 disputed stain",
    )
    proposed = turn(contractor, "haan", proposal["review"])["batch"]
    assert proposed["payable_paise"] == 0
    assert turn(worker, "antar dekho A104")["panel"] == "discrepancies"
    assert "A104/09" in turn(worker, "discrepancies A104")["guidance"]["details"]["hi"]
    assert [
        row["label"]
        for row in request(worker, "/batches/A104/evidence")["discrepancies"]
    ] == ["A104/04", "A104/09"]
    assert request(worker, "/batches/A104")["payable_paise"] == 0
    approval = turn(worker, "review return A104")["review"]
    assert turn(worker, "haan", approval)["batch"]["balance_paise"] == 152000
    draft = turn(worker, "draft dispute review A104")["review"]
    turn(worker, "haan", draft)
    payment = turn(contractor, "payment A104 1520 reference MVP-1")["review"]
    turn(contractor, "haan", payment)
    receipt = turn(worker, "review payment A104")["review"]
    turn(worker, "haan", receipt)
    assert turn(worker, "why A104")["panel"] == "timeline"
    assert turn(worker, "receipt A104")["panel"] == "receipt"
    assert turn(worker, "prepare whatsapp A104")["client_action"] == {"type": "whatsapp_prepare", "batch_id": "A104"}
    assert "1520 rupees" in request(worker, "/batches/A104/receipt")["text"]["en"]
    assert request(worker, "/batches/B205") == unrelated
    assert batch["potential_paise"] == 200000


if __name__ == "__main__":
    worker = session("worker", "WorkerDemo123!")
    contractor = session("contractor", "ContractorDemo123!")
    if "--verify" not in sys.argv:
        run(worker, contractor)
    verify(worker, contractor)
    print(
        "PASS: A104 evidence, two matched labels, private review, receipt, and role-filtered photo and wage reads"
    )
