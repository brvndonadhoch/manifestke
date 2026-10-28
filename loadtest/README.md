# Load test

Goal: prove that a ticket launch of 2,000+ registrations, with bursts of hundreds per minute, completes quickly,
never oversells and never duplicates, and find the point where the server runs out of headroom.

`register.js` (k6) ramps to **600 registrations per minute** (ten times the expected burst) for three minutes, about
2,350 registrations in total, and each simulated visitor also loads the event page first.

## 1. Prepare a staging server

Use a copy of production (same instance size, same RDS size), never production itself. On staging only:

| Setting | Value | Why |
|---|---|---|
| `THROTTLE_REGISTER` | `100000/min` | The per-IP limit would block a single load generator |
| `TURNSTILE_SECRET_KEY` | `1x0000000000000000000000000000000AA` | Cloudflare's always-pass test secret; the script sends its dummy token |
| `EMAIL_BACKEND` | `django.core.mail.backends.dummy.EmailBackend` | Do not send 2,000 real emails (the queue and EmailLog rows are still exercised) |
| `ALLOW_LOADTEST_SEED` | `true` | Lets the seed command run |

Send the load straight to the origin, or from an IP you have allow-listed in Cloudflare. Otherwise the WAF and rate
limits will (correctly) block it.

## 2. Run

```bash
# on the staging server
deploy/manage.sh seed_loadtest --yes --capacity 2500
#   -> Ready. slug=load-test-ab12 capacity=2500

# on the machine running k6 (install: https://grafana.com/docs/k6/latest/set-up/install-k6/)
mkdir -p loadtest/results
k6 run -e BASE_URL=https://staging.example.com -e SLUG=load-test-ab12 loadtest/register.js

# afterwards, on the server
deploy/manage.sh verify_loadtest load-test-ab12
```

To also test **overselling under pressure**, seed a small capacity (for example `--capacity 1500`) and add
`-e EXPECT_SOLD_OUT=true`. Registrations beyond capacity must be refused with 409 `sold_out`, and
`verify_loadtest` must still report "Consistent".

Clean up: `deploy/manage.sh seed_loadtest --yes --cleanup load-test-ab12`.

## 3. Watch while it runs

- `docker stats` (CPU of `web`, `worker`, `redis`) and the instance's CPU credit balance if it is a `t3`.
- RDS: CPU, `DatabaseConnections`, write latency.
- Celery backlog: `docker compose exec redis redis-cli -n 0 llen celery` (should stay near zero).

## 4. Pass criteria

- `registrations_unexpected` = 0 and `http_req_failed` < 1 %.
- `register` p95 < 800 ms and p99 < 1.5 s at the 600 per minute plateau.
- `verify_loadtest` prints "Consistent".
- Server CPU under about 70 % at the plateau (otherwise there is no 10x headroom: size up).
- The email queue drains within a few minutes of the end.

Record the numbers in `results-template.md`.

## 5. Notes

- The script is a **single-ticket** order. Orders with several tickets do a little more work per request; run a second
  pass with `max_tickets_per_order` raised if that matters for your event.
- Because the whole test comes from one machine, make sure the load generator itself is not the bottleneck
  (k6 reports dropped iterations if it cannot keep up).
