"""Single-origin loopback entry point for the local demo."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
import httpx
from starlette.background import BackgroundTask

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
SITE = Path(os.environ["DEMO_SITE"]).resolve()
ORIGIN = os.environ["DEMO_ORIGIN"]
HOST = urlsplit(ORIGIN).netloc
BACKEND = os.environ["DEMO_BACKEND"]
LIMIT = 6 * 1024 * 1024
HOP = {b"connection", b"keep-alive", b"proxy-authenticate", b"proxy-authorization",
       b"te", b"trailer", b"transfer-encoding", b"upgrade"}
FORWARD = {b"accept", b"content-type", b"cookie", b"origin", b"x-csrf-token", b"x-officer-session", b"range",
           b"if-none-match", b"if-modified-since", b"if-range"}
TILE_SOURCE = " https://tile.openstreetmap.org/" if os.environ.get("VITE_MAP_TILE_URL") == "https://tile.openstreetmap.org/{z}/{x}/{y}.png" else ""
CSP = (f"default-src 'self'; img-src 'self' blob: data:{TILE_SOURCE}; style-src 'self' 'unsafe-inline'; "
       "font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def static_file(path, no_cache=False):
    headers = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"}
    if no_cache:
        headers["Cache-Control"] = "no-store"
    return FileResponse(path, headers=headers)


@app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"])
async def serve(request: Request, path: str):
    if request.headers.get("host") != HOST:
        return PlainTextResponse("Unrecognized host", 421)
    if path.startswith("api/"):
        if not path.startswith("api/v1/") or any(part in {".", "..", ""} for part in path.split("/")):
            return PlainTextResponse("Not found", 404)
        if path in {"api/v1/openapi.json", "api/v1/health", "api/v1/ready"}:
            return PlainTextResponse("Not found", 404)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > LIMIT:
                return PlainTextResponse("Request too large", 413)
            body.extend(chunk)
        wire_path = request.scope["raw_path"].decode("ascii")
        target = httpx.URL(BACKEND + wire_path).copy_with(query=request.scope["query_string"])
        client = httpx.AsyncClient(timeout=httpx.Timeout(620, connect=3), trust_env=False)
        try:
            outgoing = client.build_request(request.method, target, content=bytes(body),
                                            headers=[(k, v) for k, v in request.headers.raw if k in FORWARD])
            upstream = await client.send(outgoing, stream=True)
        except httpx.HTTPError:
            await client.aclose()
            return PlainTextResponse("Backend unavailable", 502)
        except BaseException:
            await client.aclose()
            raise

        async def close():
            await upstream.aclose()
            await client.aclose()

        response = StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code,
                                     background=BackgroundTask(close))
        response.raw_headers = [(k.lower(), v) for k, v in upstream.headers.raw
                                if k.lower() not in HOP | {b"server", b"date", b"cache-control"}]
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        location = response.headers.get("Location")
        if location and location.startswith(BACKEND + "/"):
            response.headers["Location"] = location[len(BACKEND):]
        return response
    if request.method not in {"GET", "HEAD"}:
        return PlainTextResponse("Method not allowed", 405)
    candidate = (SITE / path).resolve()
    if candidate.is_relative_to(SITE) and candidate.is_file():
        return static_file(candidate, no_cache=candidate.suffix == ".html")
    if path in {"", "login", "app"} or path.startswith("app/"):
        return static_file(SITE / "index.html", no_cache=True)
    return PlainTextResponse("Not found", 404)
