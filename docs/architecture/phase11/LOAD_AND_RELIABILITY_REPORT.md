# Shadow HTTP load and reliability

Synthetic disposable PostgreSQL on loopback and two Uvicorn workers. The async SQLAlchemy pool was one connection per worker, configurable with `PILOT_POOL_SIZE`, with no overflow and 300 ms checkout timeout. The existing serving path admitted four shadow requests per worker, with a nominal eight across both workers and no shared global limiter. The normal request deadline was 20 seconds. Fault injection exercised deadlines separately.

| Concurrency | HTTP 200 / attempted | HTTP 503 | Attempted/s | Successful/s | Successful p50 / p95 / p99 ms | All p50 / p95 / p99 ms |
| ---: | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 4 / 4 | 0 | 10.66 | 10.66 | 93.77 / 94.01 / 94.01 | 93.77 / 94.01 / 94.01 |
| 2 | 12 / 12 | 0 | 10.55 | 10.55 | 185.55 / 206.93 / 206.93 | 185.55 / 206.93 / 206.93 |
| 8 | 37 / 40 | 3 | 20.58 | 19.04 | 221.20 / 388.79 / 389.16 | 291.62 / 388.79 / 389.16 |
| 20 | 38 / 100 | 62 | 50.45 | 19.17 | 211.68 / 394.73 / 396.98 | 17.02 / 390.07 / 396.98 |

Repeated reads, same-dossier concurrency and multiple officer sessions were exercised. Fault observations included HTTP 503 `SHADOW_BUSY` and `SHADOW_DATABASE_BUSY`, and HTTP 504 `SHADOW_TIMEOUT`. Client timeout and raw disconnect exercises were followed by successful reads. The run also exercised unauthorized requests, wrong assignment, invalid release pins and IDs, CSRF and Origin rejection, malformed and oversized payloads, image-size enforcement, corrupt artifacts and missing corpus stores.

Worker RSS at the final sample was 185,536 and 212,096 KiB. CPU readings at those samples were 0.3% and 66.3%. These are point observations. The small loopback run provides no estimate of production capacity, long-run saturation, or peak memory and CPU. Pool sizes other than one per worker remain unmeasured.

[Disposable load and fault runner](../../../scripts/verification/phase11/run.sh)
