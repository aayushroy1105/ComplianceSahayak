"""Bound one worker's shadow workload and return stable transport failures."""
import asyncio

from fastapi import HTTPException, Request
from fastapi.routing import APIRoute
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.requests import ClientDisconnect


MAX_BODY_BYTES = 4096
MAX_IN_FLIGHT = 4
TIMEOUT_SECONDS = 20
_slots = asyncio.BoundedSemaphore(MAX_IN_FLIGHT)


class ShadowRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request: Request):
            if _slots.locked():
                raise HTTPException(503, "SHADOW_BUSY", headers={"Retry-After": "1"})
            async with _slots:
                try:
                    async with asyncio.timeout(TIMEOUT_SECONDS):
                        if request.method == "POST":
                            body = bytearray()
                            async for chunk in request.stream():
                                if len(body) + len(chunk) > MAX_BODY_BYTES:
                                    raise HTTPException(413, "SHADOW_PAYLOAD_TOO_LARGE")
                                body.extend(chunk)

                            async def receive():
                                return {"type": "http.request", "body": bytes(body), "more_body": False}

                            request = Request(request.scope, receive=receive)
                        return await handler(request)
                except PoolTimeout as error:
                    raise HTTPException(503, "SHADOW_DATABASE_BUSY", headers={"Retry-After": "1"}) from error
                except TimeoutError as error:
                    raise HTTPException(504, "SHADOW_TIMEOUT") from error
                except ClientDisconnect as error:
                    raise HTTPException(499, "SHADOW_CLIENT_DISCONNECTED") from error

        return guarded
