import asyncio
from pathlib import Path
from typing import Any

import httpx

from api.errors import AIAPIException
from core.config import settings
from core.logging import log_event


class OCRClient:
    def __init__(self):
        self.base_url = settings.OCR_SERVICE_URL.rstrip("/")
        self.timeout = settings.OCR_TIMEOUT

    async def extract_text(self, image_path: str, scan_id: str) -> dict[str, Any]:
        """Retry a transient OCR transport failure once without retrying invalid output.

        A read timeout is not retried: the OCR worker is still busy with the abandoned
        request, so a second request only queues behind it.
        """
        log_event("ocr_client_request_start", scan_id=scan_id)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(2):
                try:
                    with open(image_path, "rb") as image:
                        async with asyncio.timeout(self.timeout):
                            response = await client.post(
                                f"{self.base_url}/extract",
                                data={"scan_id": scan_id},
                                files={"image": (Path(image_path).name, image, "image/jpeg")},
                            )
                    response.raise_for_status()
                    break
                except (httpx.ConnectError, httpx.TimeoutException, TimeoutError, httpx.RemoteProtocolError) as error:
                    if isinstance(error, (httpx.ReadTimeout, httpx.WriteTimeout, TimeoutError)):
                        log_event("ocr_client_error", reason="timeout", scan_id=scan_id)
                        raise AIAPIException(category="OCR_FAILURE",
                                             detail=f"OCR service timed out after {self.timeout}s") from None
                    if isinstance(error, httpx.TimeoutException):
                        detail = f"OCR service timed out after {self.timeout}s"
                    else:
                        detail = "Failed to connect to OCR service or worker disconnected"
                except httpx.HTTPStatusError as error:
                    code = error.response.status_code
                    detail = f"OCR service HTTP error: {code}"
                    if code not in {429, 502, 503, 504}:
                        raise AIAPIException(category="OCR_FAILURE", detail=detail) from None
                if attempt == 1:
                    log_event("ocr_client_error", reason="retry_exhausted", scan_id=scan_id)
                    raise AIAPIException(category="OCR_FAILURE", detail=f"{detail}. Retry exhausted.")
                log_event("ocr_client_retry", scan_id=scan_id, attempt=2)
                await asyncio.sleep(0.5)

        try:
            result = response.json()
        except ValueError:
            raise AIAPIException(category="OCR_FAILURE", detail="Malformed OCR response") from None
        if not isinstance(result, dict) or result.get("success") is not True:
            raise AIAPIException(category="OCR_FAILURE", detail="OCR service did not return a successful result")
        blocks = result.get("text_blocks")
        if not isinstance(blocks, list) or any(not isinstance(block, dict) or not isinstance(block.get("text"), str)
                                               for block in blocks):
            raise AIAPIException(category="OCR_FAILURE", detail="Malformed OCR text blocks")
        log_event("ocr_client_success", scan_id=scan_id, processing_time_ms=result.get("processing_time_ms"))
        return result
