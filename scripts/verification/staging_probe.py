"""Probe an explicitly selected staging stack or load-test its private AI service."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import math
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import httpx


def endpoint(value, approved_hosts):
    url = urlsplit(value)
    try:
        loopback = ipaddress.ip_address(url.hostname or "").is_loopback
    except ValueError:
        loopback = url.hostname == "localhost"
    approved = url.scheme == "https" and url.hostname in approved_hosts
    if (not url.hostname or url.username or url.password or url.query or url.fragment
            or not (approved or (loopback and url.scheme in {"http", "https"}))):
        raise ValueError("Use loopback or explicitly approve an exact HTTPS staging hostname")
    return value.rstrip("/")


def health(client, args):
    checks = (
        ("backend", args.backend + "/api/v1/ready", lambda b: b.get("status") == "ready"),
        ("AI", args.ai + "/health", lambda b: isinstance(b, dict)),
        ("OCR", args.ocr + "/health", lambda b: b.get("model_initialized") is True),
        ("anonymous dossier access", args.backend + "/api/v1/inspections", None),
    )
    results = {}
    for name, url, predicate in checks:
        try:
            result = client.get(url)
            results[name] = (result.status_code == 401 if predicate is None else
                             result.status_code == 200 and predicate(result.json()))
        except (httpx.HTTPError, ValueError, AttributeError):
            results[name] = False
    return results, all(results.values())


def load(client, args):
    image = args.image.read_bytes()
    dimensions = None
    if image.startswith(b"\xff\xd8"):
        from PIL import Image
        with Image.open(args.image) as package:
            dimensions = package.size
    if not dimensions:
        raise ValueError("Use a generated JPEG fixture")
    started = perf_counter()

    def request(index):
        start = perf_counter()
        if start - started >= args.duration:
            return None
        try:
            response = client.post(args.ai + "/ai/extract", data={"scan_id": f"staging-load-{index}"},
                                   files={"images": (args.image.name, image, "image/jpeg")})
            response.raise_for_status()
            outcome = response.json().get("extraction_outcome", "INVALID")
            if outcome not in {"SUCCESS", "PARTIAL", "FAILED"}:
                outcome = "INVALID"
        except httpx.TimeoutException:
            outcome = "TIMEOUT"
        except (httpx.HTTPError, ValueError, AttributeError):
            outcome = "ERROR"
        return (perf_counter() - start, outcome)

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        samples = [item for item in pool.map(request, range(args.requests)) if item is not None]
    elapsed = perf_counter() - started
    if not samples:
        raise ValueError("No requests started during the requested duration")
    times = sorted(value for value, _ in samples)
    counts = Counter(outcome for _, outcome in samples)
    n = len(samples)
    return {
        "requests": n, "request_limit": args.requests, "concurrency": args.concurrency,
        "worker_count_reported_by_operator": args.workers,
        "image_bytes": len(image), "image_pixels": dimensions, "request_timeout_seconds": args.timeout,
        "dispatch_duration_limit_seconds": args.duration, "elapsed_seconds": round(elapsed, 3),
        "requests_per_second": round(n / elapsed, 3), "outcomes": dict(counts),
        "failure_rate": 1 - counts["SUCCESS"] / n, "timeout_rate": counts["TIMEOUT"] / n,
        "latency_ms": {f"p{percent}": round(times[math.ceil(n * percent / 100) - 1] * 1000)
                       for percent in (50, 95, 99)},
    }, counts["SUCCESS"] == n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-staging-host", action="append", default=[])
    parser.add_argument("--timeout", type=float, default=120)
    modes = parser.add_subparsers(dest="mode", required=True)
    probe = modes.add_parser("health")
    for name in ("backend", "ai", "ocr"):
        probe.add_argument(f"--{name}", required=True)
    performance = modes.add_parser("load")
    performance.add_argument("--ai", required=True)
    performance.add_argument("--image", type=Path, required=True)
    performance.add_argument("--requests", type=int, default=4)
    performance.add_argument("--concurrency", type=int, default=2)
    performance.add_argument("--duration", type=float, default=60)
    performance.add_argument("--workers", type=int, required=True)
    args = parser.parse_args()
    try:
        for name in ("backend", "ai", "ocr"):
            if hasattr(args, name):
                setattr(args, name, endpoint(getattr(args, name), args.approved_staging_host))
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError("Timeout must be positive and finite")
        if args.mode == "load" and (not 1 <= args.concurrency <= args.requests <= 1000
                                    or not 1 <= args.workers or not 0 < args.duration <= 3600
                                    or not 0 < args.image.stat().st_size <= 5 * 1024 * 1024):
            raise ValueError("Invalid request, concurrency, worker, duration, or 5 MiB fixture limit")
        with httpx.Client(timeout=args.timeout, trust_env=False, follow_redirects=False) as client:
            result, passed = (health if args.mode == "health" else load)(client, args)
        print(json.dumps(result, indent=2))
    except ValueError as error:
        parser.error(str(error))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
