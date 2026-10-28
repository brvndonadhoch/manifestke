# Load test results

| | |
|---|---|
| Date | |
| Commit | |
| App server | (instance type, replicas, workers x threads) |
| Database | (RDS class, storage) |
| Peak rate | 600 registrations per minute for 3 minutes |

| Measure | Result | Target |
|---|---|---|
| Registrations created | | all |
| Unexpected responses | | 0 |
| register p50 / p95 / p99 / max | | p95 < 800 ms, p99 < 1.5 s |
| event page p95 | | < 400 ms |
| HTTP failures | | < 1 % |
| App CPU at plateau | | < 70 % |
| DB CPU / connections at plateau | | |
| Celery backlog at end, time to drain | | drains in minutes |
| `verify_loadtest` | | Consistent |

Conclusion and any change made (instance size, workers, indexes):
