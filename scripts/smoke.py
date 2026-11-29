"""Read-only HTTP checks through the same-origin Next.js proxy."""

import json
import http.cookiejar
import urllib.request
import urllib.error
import os

BASE = os.getenv("SMOKE_BASE_URL", "http://localhost:3000")


def session(role, password):
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )
    body = json.dumps({"email": f"{role}@swarhaq.demo", "password": password}).encode()
    client.open(
        urllib.request.Request(
            BASE + "/api/auth/login",
            data=body,
            headers={"Content-Type": "application/json"},
        )
    )
    return client


def main():
    assert urllib.request.urlopen(BASE).status == 200
    assert json.load(urllib.request.urlopen(BASE + "/api/health"))["status"] == "ok"
    worker = session("worker", "WorkerDemo123!")
    contractor = session("contractor", "ContractorDemo123!")
    w = json.load(worker.open(BASE + "/api/dashboard"))
    c = json.load(contractor.open(BASE + "/api/dashboard"))
    assert any(b["id"] == "S002" for b in w["batches"])
    assert all(b["visibility"] == "shared" for b in c["batches"])
    try:
        contractor.open(BASE + "/api/batches/S002")
        raise AssertionError("Private batch leaked")
    except urllib.error.HTTPError as exc:
        assert exc.code == 404
    assert w == json.load(worker.open(BASE + "/api/dashboard"))
    print(
        "PASS: page :3000, health, both accounts, persisted dashboards and private-data filtering"
    )


if __name__ == "__main__":
    main()
