"""Exercise a synthetic officer dossier through the local demo's public entry point."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import time

import httpx
from PIL import Image


def expect(response, status):
    if response.status_code != status:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: "
                           f"expected {status}, received {response.status_code}")
    return response


def login(client, origin, account):
    response = expect(client.post("/api/v1/auth/login", headers={"Origin": origin},
                                   data={"username": account["email"], "password": account["password"]}), 200)
    cookies = response.headers.get_list("set-cookie")
    assert any(line.startswith("officer_session=") and "httponly" in line.lower() and
               "samesite=lax" in line.lower() for line in cookies)
    assert any(line.startswith("officer_csrf=") and "httponly" not in line.lower() for line in cookies)
    client.headers.update({"X-CSRF-Token": client.cookies["officer_csrf"], "Origin": origin,
                           "X-Officer-Session": response.json()["session_id"]})


def inspect(owner, other, record):
    path = record["path"]
    expect(other.get(path), 404)
    detail = expect(owner.get(path), 200).json()
    workflow = expect(owner.get(path + "/workflow"), 200).json()
    assert workflow["locked"]
    assert {"INCONCLUSIVE_ACKNOWLEDGED", "LOCKED"} <= {item["event"] for item in workflow["audit"]}
    for field, collection in (("active", "images"), ("archived", "archived_images")):
        identifier, digest = record[field]
        assert identifier in {item["id"] for item in detail[collection]}
        url = path + f"/images/{identifier}/file"
        restored = expect(owner.get(url), 200)
        assert sha256(restored.content).hexdigest() == digest
        assert restored.headers["cache-control"] == "no-store"
        expect(other.get(url), 404)
    if "report" in record:
        version, digest = record["report"]
        url = path + f"/report/download?version={version}"
        restored = expect(owner.get(url), 200)
        assert sha256(restored.content).hexdigest() == digest
        assert restored.headers["cache-control"] == "no-store"
        expect(other.get(url), 404)
    expect(owner.patch(path + "/declarations", json={"revision": workflow["revision"],
                 "field": "PRODUCT_NAME", "value": "Locked change"}), 409)


def create(owner, other, fixture):
    base = "/api/v1/inspections"
    dossier = expect(owner.post(base, json={}), 201).json()
    path = f"{base}/{dossier['id']}"
    data = fixture.read_bytes()
    second = BytesIO()
    with Image.open(fixture) as image:
        image.resize((450, 300)).convert("RGB").save(second, "JPEG")

    def upload(content):
        image = expect(owner.post(path + "/images", files={"image": ("demo.jpg", content, "image/jpeg")}), 201).json()
        return [image["id"], sha256(content).hexdigest()]

    expect(owner.post(path + "/images", files={"image": ("oversize.jpg", b"0" * (6 * 1024 * 1024),
                                                       "image/jpeg")}), 413)
    expect(owner.post(path + "/images", files={"image": ("wrong.png", data, "image/png")}), 400)
    active = upload(data)
    archived = upload(second.getvalue())
    expect(owner.post(path + f"/images/{archived[0]}/archive", json={"reason": "Synthetic alternate view"}), 204)
    expect(other.get(path), 404)
    start = time.monotonic()
    result = expect(owner.post(path + "/extract"), 200).json()
    print(f"Synthetic OCR through proxy: {time.monotonic() - start:.2f}s")
    assert any(item["extraction_status"] == "FOUND" for item in result["declarations"])
    state = expect(owner.get(path + "/workflow"), 200).json()
    assert len(state["fields"]) == 9
    expect(owner.patch(path + "/declarations", json={"revision": state["revision"], "field": "PRODUCT_NAME",
                                                    "value": "Synthetic demo coffee"}), 204)
    state = expect(owner.get(path + "/workflow"), 200).json()
    assert state["current_assessment_id"] is None
    expect(owner.post(path + "/assess", json={"revision": state["revision"]}), 204)
    state = expect(owner.get(path + "/workflow"), 200).json()
    expect(owner.post(path + "/decisions", json={"revision": state["revision"], "outcome": "INCONCLUSIVE",
                                                "assessment_id": state["current_assessment_id"]}), 204)
    version = expect(owner.post(path + "/report"), 201).json()["version"]
    report = expect(owner.get(path + f"/report/download?version={version}"), 200)
    state = expect(owner.get(path + "/workflow"), 200).json()
    expect(owner.post(path + "/lock", json={}), 409)
    expect(owner.post(path + "/lock", json={"assessment_id": state["current_assessment_id"],
                                           "decision_id": state["current_decision_id"],
                                           "acknowledge_inconclusive": True}), 204)
    record = {"path": path, "active": active, "archived": archived,
              "report": [version, sha256(report.content).hexdigest()]}
    inspect(owner, other, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--logins", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--photo", type=Path,
                        default=Path(__file__).resolve().parents[2] / "tests/fixtures/sample_package.jpg")
    parser.add_argument("--inspect-only", action="store_true")
    args = parser.parse_args()
    if not args.inspect_only and args.record.exists():
        parser.error("Use a fresh output record")
    accounts = json.loads(args.logins.read_text())
    origin = f"http://127.0.0.1:{args.port}"
    with (httpx.Client(base_url=origin, trust_env=False, timeout=130) as owner,
          httpx.Client(base_url=origin, trust_env=False, timeout=130) as other):
        expect(owner.get("/app/history"), 200)
        expect(owner.get("/", headers={"Host": "unexpected.invalid"}), 421)
        for path in ("/docs", "/extract", "/uploads/demo.jpg", "/api/v1/openapi.json", "/api/v1/ready"):
            expect(owner.get(path), 404)
        expect(owner.get("/api/v1/inspections"), 401)
        login(owner, origin, accounts[0])
        login(other, origin, accounts[1])
        expect(owner.post("/api/v1/inspections", headers={"Origin": "https://foreign.invalid"}, json={}), 403)
        csrf = owner.headers.pop("X-CSRF-Token")
        expect(owner.post("/api/v1/inspections", json={}), 403)
        owner.headers["X-CSRF-Token"] = csrf
        if args.inspect_only:
            inspect(owner, other, json.loads(args.record.read_text()))
        else:
            record = create(owner, other, args.photo)
            with args.record.open("x") as output:
                json.dump(record, output)
    print("PASS: proxy, authentication, CSRF, officer isolation, lock, audit and stored files")


if __name__ == "__main__":
    main()
