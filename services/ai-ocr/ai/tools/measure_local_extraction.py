"""Measure extraction latency on an isolated loopback AI/OCR deployment."""
import argparse
import asyncio
import json
from pathlib import Path
import platform
from time import perf_counter

import httpx


async def measure(port, photos, count, concurrency, timeout):
    images = [(photo.name, photo.read_bytes(), "image/jpeg") for photo in photos]
    durations = []
    outcomes = []
    semaphore = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async def trial(index):
            async with semaphore:
                start = perf_counter()
                try:
                    response = await client.post(f"http://127.0.0.1:{port}/ai/extract",
                                                 data={"scan_id": f"load-{index}", "image_ids": [f"panel-{index}"]},
                                                 files={"images": images[index % len(images)]})
                    response.raise_for_status()
                    body = response.json()
                    result = body.get("extraction_outcome", "INVALID")
                    outcomes.append(result if result in {"SUCCESS", "PARTIAL", "FAILED"} else "INVALID")
                except httpx.TimeoutException:
                    outcomes.append("TIMEOUT")
                except (httpx.HTTPError, ValueError):
                    outcomes.append("ERROR")
                durations.append(round((perf_counter() - start) * 1000))

        await asyncio.gather(*(trial(index) for index in range(count)))

    from collections import Counter
    from math import ceil
    durations.sort()
    totals = Counter(outcomes)
    return {"host": platform.platform(), "requests": count, "concurrency": concurrency, "timeout_seconds": timeout,
            "outcomes": dict(totals), "failure_rate": 1 - totals["SUCCESS"] / count,
            "timeout_rate": totals["TIMEOUT"] / count,
            "latency_ms": {f"p{n}": durations[ceil(count * n / 100) - 1] for n in (50, 95, 99)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos", type=Path, nargs="+")
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--requests", type=int, default=4)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    if not 1 <= args.concurrency <= args.requests <= 100 or args.timeout <= 0:
        parser.error("Use 1–100 requests, concurrency no greater than requests, and a positive timeout.")
    print(json.dumps(asyncio.run(measure(args.port, args.photos, args.requests, args.concurrency, args.timeout)), indent=2))
