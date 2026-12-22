# Shadow HTTP load and reliability

Disposable Uvicorn on loopback, one worker, PostgreSQL pool deliberately limited to two connections with zero overflow and a 300 ms checkout timeout. Shadow admission cap was four calls per worker and the request deadline was 20 seconds. Duplicate requests and two distinct authorized officer sessions used the same immutable corpus, separate assigned dossiers and a synthetic workflow fixture.

| Trial | Result |
| --- | --- |
| Two concurrent authorized requests, six batches | 12/12 HTTP 200 in 0.934 s, 12.85 requests/s. Worst latency 158.18 ms. |
| Twenty concurrent requests, five batches | 100 attempts in 1.625 s, 61.54 attempts/s. Twenty HTTP 200 and 80 controlled HTTP 503, zero unexpected statuses. Successful throughput 12.31/s. |
| All overload latencies | p50 17.94 ms, p95 316.30 ms, p99 337.81 ms. |
| Successful overload latencies | p50 313.89 ms, p95 and p99 337.81 ms. |
| Uvicorn process resource sample | RSS 108,944 KiB before and 244,736 KiB after. ps CPU snapshots 60.3% and 67.5%. Samples are neither peak RSS nor sustained CPU measurements. |

The overload mix included wrong-dossier requests. Saturated requests may fail admission before assignment policy is reached. A separate uncrowded authenticated cross-dossier request returned 404. Under an exclusive auth table lock, the two occupied connections produced 504 deadlines and an additional request returned 503 SHADOW_DATABASE_BUSY. Short-timeout client cancellation, a raw partial-body disconnect, lock release and a successful follow-up request were exercised. This verifies recoverability. It does not show that an already-started filesystem worker stops immediately on cancellation.

Other cases passed. Unauthorized 401, invalid candidate 404, rejected release pin 409, malformed JSON 422, oversized shadow input 413, oversized evidence-image upload 400, invalid CSRF and untrusted Origin 403, corrupt original and missing source-store detection. Shadow endpoints do not accept document uploads. A separate oversized-document upload path is unavailable through this feature.

This is a constrained local backpressure test. These results do not establish sustained high-volume capacity, production request rates, worker fairness or peak resource usage.
