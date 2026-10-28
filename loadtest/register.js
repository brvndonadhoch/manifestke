// k6 load test: a ticket launch. About 2,350 registrations in 5 minutes (peak 600 per minute, ten times
// the expected burst of "hundreds per minute"), plus page loads. Run it against STAGING, never production.
//
//   k6 run -e BASE_URL=https://staging.example.com -e SLUG=load-test-ab12 loadtest/register.js
//
// Before running, see loadtest/README.md (rate limits, Turnstile and email must be relaxed on staging).
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const SLUG = __ENV.SLUG;
const TOKEN = __ENV.TURNSTILE_TOKEN || 'XXXX.DUMMY.TOKEN.XXXX'; // accepted by Cloudflare's test secret
const PEAK = parseInt(__ENV.PEAK_PER_MIN || '600', 10); // registrations per minute at the top of the ramp
const RUN = Date.now().toString(36); // keeps emails unique between runs
const EXPECT_SOLD_OUT = (__ENV.EXPECT_SOLD_OUT || 'false') === 'true';

if (!SLUG) throw new Error('Set -e SLUG=<event slug> (create one with: manage.py seed_loadtest --yes)');

const created = new Counter('registrations_created');
const soldOut = new Counter('registrations_sold_out');
const unexpected = new Counter('registrations_unexpected');

export const options = {
  scenarios: {
    launch: {
      executor: 'ramping-arrival-rate',
      startRate: Math.round(PEAK / 10),
      timeUnit: '1m',
      preAllocatedVUs: 100,
      maxVUs: 1000,
      stages: [
        { target: Math.round(PEAK / 6), duration: '30s' },
        { target: PEAK, duration: '1m' },
        { target: PEAK, duration: '3m' },
        { target: Math.round(PEAK / 6), duration: '30s' },
      ],
    },
  },
  thresholds: {
    'http_req_duration{name:register}': ['p(95)<800', 'p(99)<1500'],
    'http_req_duration{name:event_page}': ['p(95)<400'],
    registrations_unexpected: ['count==0'],
    http_req_failed: ['rate<0.01'],
  },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  // 1. An attendee opens the page (the real site serves this from the edge cache; here it hits the origin).
  const page = http.get(`${BASE}/api/v1/public/events/${SLUG}/`, { tags: { name: 'event_page' } });
  check(page, { 'event page 200': (r) => r.status === 200 });
  sleep(Math.random() * 2); // time to fill in the form

  // 2. They submit. Unique email and idempotency key per iteration.
  const id = `${RUN}-${__VU}-${__ITER}`;
  const body = JSON.stringify({
    participants: [{ first_name: 'Load', last_name: `Test${__ITER}`, email: `lt-${id}@example.test` }],
    buyer: { first_name: 'Load', last_name: 'Buyer', email: `buyer-${id}@example.test`, confirmation_email: `buyer-${id}@example.test` },
    turnstile_token: TOKEN,
  });
  const res = http.post(`${BASE}/api/v1/public/events/${SLUG}/register/`, body, {
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': `lt${id}` },
    tags: { name: 'register' },
    responseCallback: http.expectedStatuses(201, 409),
  });

  if (res.status === 201 && res.json('registrations.0.ticket_code')) created.add(1);
  else if (res.status === 409 && res.json('code') === 'sold_out' && EXPECT_SOLD_OUT) soldOut.add(1);
  else {
    unexpected.add(1);
    console.error(`unexpected ${res.status}: ${String(res.body).slice(0, 200)}`);
  }
}

export function handleSummary(data) {
  const m = data.metrics;
  const ms = (name, stat) => (m[name] && m[name].values[stat] !== undefined ? m[name].values[stat].toFixed(0) + ' ms' : 'n/a');
  const lines = [
    '',
    'LOAD TEST SUMMARY',
    `created=${m.registrations_created ? m.registrations_created.values.count : 0}  sold_out=${m.registrations_sold_out ? m.registrations_sold_out.values.count : 0}  unexpected=${m.registrations_unexpected ? m.registrations_unexpected.values.count : 0}`,
    `register   p50 ${ms('http_req_duration{name:register}', 'med')}  p95 ${ms('http_req_duration{name:register}', 'p(95)')}  p99 ${ms('http_req_duration{name:register}', 'p(99)')}  max ${ms('http_req_duration{name:register}', 'max')}`,
    `event page p50 ${ms('http_req_duration{name:event_page}', 'med')}  p95 ${ms('http_req_duration{name:event_page}', 'p(95)')}`,
    `http_req_failed ${m.http_req_failed ? (m.http_req_failed.values.rate * 100).toFixed(2) : 'n/a'} %   requests ${m.http_reqs ? m.http_reqs.values.count : 0}   peak rate ${m.http_reqs ? m.http_reqs.values.rate.toFixed(1) : 'n/a'}/s`,
    '',
    'Next: python manage.py verify_loadtest <slug>   (checks no overselling or duplicates)',
    '',
  ];
  return { stdout: lines.join('\n'), 'loadtest/results/summary.json': JSON.stringify(data, null, 2) };
}
