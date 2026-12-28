"""Slow repeated wrong passwords for one account.

Keyed on the account, not the address: behind the demo proxy every client has the same address.
The wait grows to at most 30 seconds and never becomes a lock. State is per server process.
"""
import time

FREE_ATTEMPTS = 5
MAX_WAIT_SECONDS = 30
FORGET_AFTER_SECONDS = 15 * 60
MAX_ACCOUNTS = 10_000

_failures: dict[str, tuple[int, float]] = {}  # account -> (consecutive failures, time of the last one)


def _key(email: str) -> str:
    return email.strip().casefold()


def seconds_to_wait(email: str, now: float | None = None) -> int:
    now = time.monotonic() if now is None else now
    count, last = _failures.get(_key(email), (0, 0.0))
    if count < FREE_ATTEMPTS:
        return 0
    wait = min(2 ** (count - FREE_ATTEMPTS), MAX_WAIT_SECONDS)
    return max(0, int(last + wait - now + 0.999))


def record_failure(email: str, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    key = _key(email)
    count, last = _failures.pop(key, (0, now))
    if now - last > FORGET_AFTER_SECONDS:
        count = 0
    while len(_failures) >= MAX_ACCOUNTS:  # made-up addresses must not grow memory without bound
        _failures.pop(next(iter(_failures)))
    _failures[key] = (min(count + 1, 1000), now)


def reset(email: str | None = None) -> None:
    if email is None:
        _failures.clear()
    else:
        _failures.pop(_key(email), None)
