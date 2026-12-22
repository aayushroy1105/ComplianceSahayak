import asyncio
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from PIL import Image
from sqlalchemy import text
from app.db.session import engine
from app.services.session_service import CSRF_COOKIE, SESSION_HEADER

API = os.environ["P6_API"]
ROOT = Path(os.environ["P6_REPO"])
MAP = json.loads(Path(os.environ["SHADOW_MAPPING_PATH"]).read_text())
pin = {"research_release_id": MAP["research_release_id"], "research_release_sha256": MAP["archive_sha256"],
       "event_date": "2025-03-01"}
tables = ("inspections", "inspection_assessments", "officer_decisions", "audit_logs",
          "declaration_revisions", "inspection_images", "ocr_results", "violations", "remediation_assessments",
          "legal_ruleset")


async def snapshot():
    async with engine.connect() as db:
        identity = (await db.execute(text("select current_database(), inet_server_port()"))).one()
        assert tuple(identity) == ("corpus_pass2_shadow", int(os.environ["POSTGRES_PORT"]))
        result = {}
        for table in tables:
            rows = await db.execute(text(f"select to_jsonb(t)::text from {table} t order by id"))
            result[table] = sha256("".join(rows.scalars()).encode()).hexdigest()
        return result


def upload_digests():
    root = Path(os.environ["UPLOAD_DIR"])
    assert root.is_relative_to(Path(os.environ["P6_SCRATCH"]))
    return {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


async def login(client, who):
    res = await client.post("/auth/login", data={"username": f"pass6-{who}@example.com",
                                                  "password": os.environ["P6_PASSWORD"]})
    assert res.status_code == 200
    client.headers.update({SESSION_HEADER: res.json()["session_id"], "X-CSRF-Token": client.cookies[CSRF_COOKIE]})


async def setup(client):
    response = await client.post("/inspections", json={"latitude": 19, "longitude": 72})
    assert response.status_code == 201, response.text
    path = "/inspections/" + response.json()["id"]
    image = (ROOT / "tests/fixtures/sample_package.jpg").read_bytes()
    uploaded = await client.post(path + "/images", data={"image_type": "LABEL"},
                                 files={"image": ("fixture.jpg", image, "image/jpeg")})
    assert uploaded.status_code == 201, uploaded.text
    image_id = uploaded.json()["id"]
    for index, role in enumerate(("FRONT", "BACK", "SIDE", "MRP", "BARCODE", "QR", "EVIDENCE", "OTHER"), 1):
        output = BytesIO()
        Image.new("RGB", (32, 32), (index * 25, 30, 60)).save(output, format="PNG")
        response = await client.post(path + "/images", data={"image_type": role},
                                     files={"image": (f"{role}.png", output.getvalue(), "image/png")})
        assert response.status_code == 201, response.text
    extracted = await client.post(path + "/extract")
    assert extracted.status_code == 200, extracted.text
    revision = (await client.get(path + "/workflow")).json()["revision"]
    changed = await client.patch(path + "/declarations", json={
        "revision": revision, "field": "PRODUCT_NAME", "value": "Synthetic officer product",
    })
    assert changed.status_code == 204, changed.text
    revision = (await client.get(path + "/workflow")).json()["revision"]
    assessed = await client.post(path + "/assess", json={"revision": revision})
    assert assessed.status_code == 204, assessed.text
    return path, image_id, sha256(image).hexdigest()


async def main():
    host = urlsplit(API)
    assert host.hostname == "127.0.0.1" and host.port >= 49152
    assert os.environ["POSTGRES_DB"] == "corpus_pass2_shadow"
    async with httpx.AsyncClient(base_url=API, timeout=35) as a, httpx.AsyncClient(base_url=API, timeout=35) as b:
        await asyncio.gather(login(a,"a"), login(b,"b"))
        path, image_id, image_hash = await setup(a)
        other = await b.post("/inspections", json={})
        assert other.status_code == 201
        other_path = "/inspections/" + other.json()["id"]
        end = "/shadow/evaluations/P6-DUTY-003"
        uri = path + end
        before = await snapshot()
        original_uploads = upload_digests()
        assert len(original_uploads) >= 9
        all_records = [row["candidate_id"] for row in MAP["candidates"]]
        all_records.extend(row["exemption_id"] for row in MAP["exemption_records"])
        checked = Counter()
        for identifier in all_records:
            response = await a.post(path + "/shadow/evaluations/" + identifier, json=pin)
            assert response.status_code == 200, response.text
            state = response.json()
            assert state["decision_grade"] is False and state["persisted"] is False
            assert state["technical_state"] in {"BLOCKED_BY_QUARANTINE", "HISTORICAL_VERSION",
                                                "LEGAL_REVIEW_REQUIRED", "SOURCE_UNVERIFIED"}
            checked[state["technical_state"]] += 1
        print(json.dumps({"records_checked":len(all_records),"dispositions":checked}),flush=True)
        workflow = (await a.get(path + "/workflow")).json()
        first = await a.post(uri, json=pin)
        assert first.status_code == 200, first.text
        result = first.json()
        assert result["technical_state"] == "BLOCKED_BY_QUARANTINE", result
        evidence = result["dossier_evidence"]
        assert next(s["source_sha256"] for s in evidence["sources"] if s["image_id"] == image_id) == image_hash
        assert {s["surface_hint"] for s in evidence["sources"]} == {
            "FRONT", "BACK", "SIDE", "LABEL", "MRP", "BARCODE", "QR", "EVIDENCE", "OTHER",
        }
        assert all(s["state"] == "BYTES_VERIFIED" for s in evidence["sources"])
        assert evidence["ocr"][0]["image_id"] == image_id
        assert evidence["comparisons"][0]["state"] == "CONTRADICTORY_OBSERVATION"
        assert (await b.post(uri, json=pin)).status_code == 404
        assert (await a.post(uri.replace("003", "999"), json=pin)).status_code == 404
        assert (await a.post(uri, json={**pin, "research_release_sha256": "0"*64})).status_code == 409
        assert (await a.post(uri, content="{", headers={"Content-Type": "application/json"})).status_code == 422
        assert (await a.post(uri, content=b"x"*4100)).status_code == 413
        assert (await a.post(uri, headers={"Origin": "https://untrusted.invalid"}, json=pin)).status_code == 403
        csrf = a.headers.pop("X-CSRF-Token")
        assert (await a.post(uri, json=pin)).status_code == 403
        a.headers["X-CSRF-Token"] = csrf
        async with httpx.AsyncClient(base_url=API) as anonymous:
            assert (await anonymous.post(uri, json=pin)).status_code == 401
        async def one(client=a, target=uri):
            began = perf_counter()
            response = await client.post(target, json=pin)
            return (response.status_code, perf_counter()-began)
        for concurrency, batches in ((1, 4), (2, 6), (8, 5), (20, 5)):
            rows = []
            started = perf_counter()
            for _ in range(batches):
                rows.extend(await asyncio.gather(*(one(a, uri) if n % 2 == 0 else one(b, other_path+end)
                                                    for n in range(concurrency))))
            elapsed = perf_counter()-started
            counts = Counter(code for code,_ in rows)
            assert counts[200] and set(counts) <= {200,503}, counts
            times = sorted(t for _,t in rows)
            success = sorted(t for code,t in rows if code == 200)
            quantiles = lambda samples: {str(k): round(samples[min(len(samples)-1, int(len(samples)*k/100))]*1000,2)
                                         for k in (50,95,99)}
            print(json.dumps({"concurrency":concurrency,"requests":len(rows),"seconds":elapsed,
                              "attempts_per_second":len(rows)/elapsed,"success_per_second":len(success)/elapsed,
                              "statuses":counts,"all_ms":quantiles(times),"success_ms":quantiles(success)}),flush=True)
        assert await snapshot()==before
        assert (await a.get(path + "/workflow")).json()==workflow

        async with engine.begin() as blocker:
            await blocker.execute(text("lock table auth_sessions in access exclusive mode"))
            pending = [asyncio.create_task(a.post(uri,json=pin)) for _ in range(8)]
            await asyncio.sleep(0.1)
            try:
                await a.post(uri, json=pin, timeout=0.03)
            except httpx.TimeoutException:
                pass
            faults = [(response.status_code,response.json()["detail"]) for response in await asyncio.gather(*pending)]
            assert (503,"SHADOW_DATABASE_BUSY") in faults and (504,"SHADOW_TIMEOUT") in faults, faults
            print(json.dumps({"faults":[list(pair) for pair in faults]}),flush=True)
        assert (await a.post(uri,json=pin)).status_code==200
        host = urlsplit(API)
        _, writer = await asyncio.open_connection(host.hostname,host.port)
        writer.write(f"POST /api/v1{uri} HTTP/1.1\r\nHost: {host.netloc}\r\nContent-Length: 30\r\n\r\n{{".encode())
        await writer.drain()
        writer.close()
        await writer.wait_closed()
        assert (await a.post(uri,json=pin)).status_code==200

        async with engine.connect() as db:
            absolute = (await db.execute(text("select storage_path from inspection_images where id=:id"),
                                         {"id":image_id})).scalar_one()
        artifact=Path(absolute)
        if not artifact.is_absolute():
            artifact=Path(os.environ["UPLOAD_DIR"])/artifact.name
        assert artifact.is_relative_to(Path(os.environ["P6_SCRATCH"]))
        bytes_before=artifact.read_bytes()
        artifact.write_bytes(b"corrupt fixture")
        try:
            broken=(await a.post(uri,json=pin)).json()["dossier_evidence"]
            assert broken["ocr"]==[] and any(s["image_id"]==image_id and s["state"]=="SOURCE_INTEGRITY_FAILURE" for s in broken["sources"])
        finally:
            artifact.write_bytes(bytes_before)
        store=Path(os.environ["COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE"])
        store.rename(store.with_name("missing-store"))
        try:
            missing=(await a.post(uri,json=pin)).json()
            assert missing["technical_state"]=="SOURCE_UNVERIFIED" and missing["dossier_evidence"] is None
        finally:
            store.with_name("missing-store").rename(store)
        large=await a.post(path+"/images",data={"image_type":"EVIDENCE"},
                           files={"image":("big.jpg",b"x"*(6*1024*1024),"image/jpeg")})
        assert large.status_code==400,large.text
        assert await snapshot()==before
        assert artifact.read_bytes() == bytes_before
        assert upload_digests() == original_uploads
        print(json.dumps({"verified_before_after_upload_files": len(original_uploads)}), flush=True)
        print(json.dumps({"invariants":list(before), "before_after_digests": before,
                          "photo_sha256":image_hash,"verified_surfaces":sorted(s["surface_hint"] for s in evidence["sources"]),"existing_system_status":workflow["assessments"][0]["result"]["status"],
                          "shadow":result["technical_state"],"comparison":evidence["comparisons"][0]["state"],
                          "ocr_text":evidence["ocr"][0]["value"],"officer_text":evidence["officer"][0]["value"],
                          "checks":"authorization, pin, 404, CSRF, Origin, 413, malformed, pool exhaustion, timeout, cancellation, artifact tamper, missing corpus, oversized upload"}))

asyncio.run(main())
