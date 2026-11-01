# Manifest.KE

Event registration for organizers and attendees. Organizers build registration forms (participant and buyer sections,
12 field types, conditional fields, versioned so old registrations never break), publish a fast mobile-first page, and
manage participants, check-in, exports and a dashboard. Attendees register on `/e/<slug>`, get a confirmation email with a
QR code per ticket, and can never oversell an event or register the same address twice.

Django 5.2 + DRF, PostgreSQL, Redis + Celery, React + Vite + TypeScript. Deploys to AWS EC2 behind Cloudflare.

| Folder | What it is |
|---|---|
| `backend/` | Django project: `accounts`, `organizations`, `events`, `registrations`, `audit`, `core` |
| `frontend/` | React: the organizer app (`index.html`) and the public registration page (`public.html`) |
| `deploy/`, `docker-compose.prod.yml`, `.github/workflows/` | Production image, nginx, deploy and backup scripts, CI/CD |
| `docs/RUNBOOK.md` | AWS and Cloudflare setup, everyday operations, restore, troubleshooting, scaling |
| `loadtest/` | k6 launch simulation and the consistency check |

## Quick start (local development)

Prerequisites: Python 3.12 or 3.13 (3.14 needs Django 5.2.8 or later, which `requirements.txt` already requires) and Node 20 or later.

Activate the virtual environment with the command for your shell (the Windows scripts live in `.venv\Scripts`,
not `.venv/bin`):

| Shell | Command |
|---|---|
| PowerShell (Windows) | `.venv\Scripts\Activate.ps1` (if scripts are blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once) |
| Git Bash (Windows) | `source .venv/Scripts/activate` |
| Command Prompt (Windows) | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

The prompt shows `(.venv)` once it is active.

```bash
# 1. Backend
cp .env.example .env                       # DEBUG=true and a development SECRET_KEY; Django reads this file
cd backend
python -m venv .venv                       # then activate it with the command above
pip install -r requirements.txt -r requirements-dev.txt
python manage.py makemigrations            # only if the migrations/ folders hold just __init__.py; commit the result
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver                 # http://127.0.0.1:8000

# 2. Front end, in a second terminal
cd frontend
npm install
npm run dev                                # http://localhost:5173 (proxies /api to Django)

# 3. Tests
cd backend && python manage.py test        # server
cd frontend && npm test && npm run typecheck
```

Without Redis, development runs background jobs (emails, exports) inside the request and prints emails in the terminal.
When running Django directly on your host, leave `REDIS_URL` and `CELERY_BROKER_URL` unset; `redis` is a Docker Compose
hostname and is only resolvable inside the Compose network. Compose configures its own Redis URLs for containerized services.
SQLite is the default database; set `DATABASE_URL=postgres://...` to use PostgreSQL (CI and production do).
Register at http://localhost:5173/register, create an event, publish it, and open `/e/<its-slug>`.

## The Django admin

`/admin/` (or `/<ADMIN_URL>`, such as `/manage/`) is the staff-only data admin. Set `ADMIN_URL` without a leading slash
and with a trailing slash (for example, `ADMIN_URL=manage/`). It has a dark sidebar built from the admin's own navigation, a
dashboard with platform-wide counts, and list pages with search and filters for users, organizations, events, forms,
orders, registrations, email logs, exports and the audit log. The skin is one stylesheet,
`backend/core/static/branding/admin.css` (colours are variables at the top), plus small template overrides in
`backend/templates/admin/`. It is light-theme only. Organizers use the web app, not this.

## Configuration

Settings come from environment variables; in development Django also reads `.env`. The ones you will touch
(the full annotated list is `deploy/env.production.example`):

| Variable | Purpose |
|---|---|
| `DEBUG`, `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` | Core. `SECRET_KEY` is required unless `DEBUG=true`. Back up the encryption key: it protects stored 2FA secrets |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL`, `ADMIN_URL` | Your domain, and where the Django admin lives |
| `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` | Data stores |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `PUBLIC_MEDIA_BASE_URL` | Cover images, attendee uploads, exports (credentials come from the instance role) |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | Cloudflare Turnstile on the public form |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL`, `EMAIL_TICKETS_TO_PARTICIPANTS` | Amazon SES over SMTP, and whether each participant also gets their own ticket |
| `SENTRY_DSN`, `LOG_LEVEL` | Monitoring |
| `WEB_REPLICAS`, `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `THROTTLE_REGISTER` | Capacity (see the runbook, "Sizing") |

Note on names: the visible product name is Manifest.KE. Internal identifiers (the `eventreg` Docker project, database
and ECR repository names, the npm package name) are unchanged on purpose, so existing databases, volumes and deployments
keep working. They can be renamed later in one step.

Deployment, scaling and troubleshooting: `docs/RUNBOOK.md`. Load testing: `loadtest/README.md`.

# Build log by phase

## Phase (a): setup, auth, models

Included: project layout, env-driven settings, session auth with CSRF, email/password,
password reset (via Celery), optional TOTP 2FA (secret encrypted at rest), organizations with
owner/editor/viewer roles, object-level permission helper, audit log, and the data model
(Organization, Membership, Event, Form, FormVersion, Order, Registration, EmailLog, AuditLog).

### Run locally

    cp .env.example .env
    docker compose up -d db redis
    cd backend
    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt
    export DATABASE_URL=postgres://eventreg:eventreg@localhost:5432/eventreg
    python manage.py makemigrations     # first run only: commit the generated migrations
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver

With Docker only: `docker compose up --build`, then
`docker compose exec web python manage.py migrate`.

### Tests

    cd backend && python manage.py test

### Auth API (`/api/v1/auth/`)

`csrf/` (GET, sets cookie; send it back as `X-CSRFToken`), `register/`, `login/` (add `otp` when 2FA is on;
a 401 with `otp_required: true` means a code is needed), `logout/`, `me/`, `password-reset/`,
`password-reset/confirm/`, `2fa/setup/`, `2fa/enable/`, `2fa/disable/`.
`GET /api/v1/organizations/` lists your organizations and roles. `GET /healthz` is the health check.
OpenAPI docs are at `/api/docs/` when `DEBUG=true`.

### Design notes

- Form schemas are immutable `FormVersion` rows. Orders and registrations point at the version they were
  submitted under, and answers are keyed by each field's stable `key`.
- Overselling is blocked in the database: `registered_count <= capacity` is a CHECK constraint.
  The atomic `UPDATE ... WHERE registered_count + n <= capacity` arrives in phase d.
- One active registration per participant email per event is a partial unique index. Cancelling frees the email.
- CORS is off: the admin SPA is served from the same origin as the API.

## Phase (b): events and form builder API

All under `/api/v1/` and authenticated. Roles: viewer reads, editor writes, owner deletes.
Events in organizations you don't belong to return 404.

| Endpoint | Purpose |
|---|---|
| `GET/POST /events/` | List (filters: `status`, `organization`, `q`, `ordering`; paginated) and create |
| `GET/PATCH/DELETE /events/{id}/` | Retrieve, update, delete (409 when the event has registrations) |
| `POST /events/{id}/publish/`, `unpublish/` | Status changes. Slug is locked while published |
| `POST /events/{id}/duplicate/` | Draft copy with the current form (optional `name`) |
| `GET /events/slug-available/?slug=&exclude=` | Mini-site URL check |
| `POST /events/{id}/cover-upload-url/` | Presigned S3 POST (`content_type`: jpeg, png or webp, max 5 MB). Then `PATCH cover_image_key` with the returned `key` |
| `GET/PUT /events/{id}/form/` | Read or save the form. `PUT` takes `{name, base_version, schema}`; a stale `base_version` returns 409, and an unchanged schema creates no new version |
| `GET /events/{id}/form/versions/`, `versions/{n}/` | History and any past schema |

Form schemas are cleaned on save (HTML stripped from text, unknown keys dropped). Validation rules are typed
(`min_length`, `max`, `min_date`, `allowed_extensions`, ...); regex rules are intentionally unsupported.
`visible_if` is `{"field": key, "equals": value}` and may only reference a field above it in the same section.

Cover uploads need `AWS_STORAGE_BUCKET_NAME` (and a bucket CORS rule allowing `POST` from your admin origin).
Without it the endpoint returns 503. Install the new dependency with `pip install -r requirements.txt`.

## Phase (d): public registration

Attendees open `/e/<slug>` (a separate, small front-end bundle, `public.html`). Endpoints, all anonymous, under
`/api/v1/public/`:

| Endpoint | Purpose |
|---|---|
| `GET events/{slug}/` | Event card + form schema + availability. Published events only. Cached 60 s in Redis and at the edge (`s-maxage=60`); it never includes exact counts |
| `POST events/{slug}/register/` | Submit an order: `{participants: [answers...], buyer: answers, turnstile_token}` with an `Idempotency-Key` header |
| `POST events/{slug}/upload-url/` | Presigned S3 POST for file-upload fields (private `uploads/` prefix) |
| `GET registrations/{code}/` | Ticket details for the confirmation page |

How an order is processed (`registrations/services.py`):
1. A request whose `Idempotency-Key` was already used returns the original order (200) and never needs a fresh Turnstile token.
2. Answers are validated against the form version in force, with the same rules and messages as the browser
   (`registrations/validation.py` mirrors `frontend/src/form-renderer/validate.ts`; both have parity tests). Hidden
   conditional fields are ignored; unknown keys are dropped. Errors come back as `{buyer: {...}, participants: [{...}]}`.
3. Turnstile is verified (after validation, so a typo does not burn the single-use token). It fails closed.
4. In one transaction: `UPDATE event SET registered_count = registered_count + n WHERE registered_count <= capacity - n`
   (zero rows = 409 `sold_out`), then the order and registrations are created. Two concurrent orders can never oversell,
   and the CHECK constraint is a second line of defence.
5. After commit, a confirmation task is queued (phase (e) sends the email).

Responses: 201 created, 200 replay, 400 `validation_error`, 403 `turnstile_failed`, 404, 409 `sold_out` /
`registration_closed` / `duplicate_email` (one active registration per participant email per event; cancelling frees it).

Per-IP rate limits (`THROTTLE_REGISTER`, default 20/min) use `CF-Connecting-IP`.
The public cache is cleared whenever an organizer edits, publishes, unpublishes, deletes or saves the form.

### Try it

1. Publish an event in the admin, then open http://localhost:5173/e/your-slug
2. Register. With no Turnstile keys set and `DEBUG=true`, the challenge is skipped.
3. To exercise Turnstile, uncomment the test keys in `.env`, restart Django and reload the page.

Run `python manage.py test registrations`. The parallel-orders test needs PostgreSQL and is skipped on SQLite.

## Phase (e): emails, participants, exports, dashboard

New dependencies: `segno` (QR codes, pure Python) and `openpyxl` (Excel). After pulling this phase run
`pip install -r requirements.txt`, then `python manage.py makemigrations registrations` and `python manage.py migrate`
(it adds `ExportJob` and two retry fields on `EmailLog`).

**Background jobs.** Production runs a Celery worker and beat (`celery -A config worker -l info`, `celery -A config beat -l info`).
For local development without Redis set `CELERY_TASK_ALWAYS_EAGER=true` in `.env`: jobs then run inside the request and
emails are printed in the terminal.

**Confirmation emails** (`registrations/emails.py`, templates in `registrations/templates/registrations/email/`).
After an order commits, the buyer gets one email listing every ticket, each with a QR code (the ticket code) embedded
inline, plus a plain-text version. Participants who gave their own address get their own ticket too
(`EMAIL_TICKETS_TO_PARTICIPANTS`). Every email has an `EmailLog` row. Sending is idempotent (a sent log is never sent again),
failures are recorded, and a beat task every 5 minutes re-queues orders whose email was never queued and retries failures
with backoff (5, 10, 20, 40 minutes; 5 attempts). `GET /api/v1/public/registrations/{code}/qr.png` serves the QR image.
Amazon SES: verify the sending domain, move out of the SES sandbox, and set the `EMAIL_*` variables (see `.env.example`).

**Organizer API** (under `/api/v1/events/{id}/`, viewers read, editors change):

| Endpoint | Purpose |
|---|---|
| `GET participants/` | Search (`q`: name, email, ticket code, buyer email), `status`, `checked_in=yes/no`, `ordering`, paginated |
| `GET/PATCH participants/{rid}/` | Details with labels from the form version used; edit answers (validated, duplicate email = 409) |
| `POST participants/{rid}/cancel/` | Cancel: frees the place and the email; repeating it changes nothing |
| `POST participants/{rid}/check-in/` | `{checked_in: true/false}` |
| `POST participants/{rid}/resend/` | Send the ticket email again (to the participant, else the buyer) |
| `GET dashboard/` | Totals, capacity used, registrations per day (in the event's time zone) |
| `POST exports/` `{format: csv\|xlsx, q, status, checked_in}` | Starts a background export of the filtered list (editors only; one at a time) |
| `GET exports/{id}/`, `.../download/` | Status, then a short-lived signed S3 link (or the local file in development) |

Exports stream in chunks, neutralise spreadsheet formulas (`=`, `+`, `-`, `@`), use option labels, and keep columns from older
form versions. Files are deleted after 7 days (also add an S3 lifecycle rule on `exports/`). The audit log records
organizer actions with field names only, never personal data.

Tests: `python manage.py test registrations`.

## Phase (f): load test, hardening, deployment

- **Load test**: `loadtest/` (k6): 600 registrations per minute at the peak, about 2,350 in five minutes, then
  `manage.py verify_loadtest` proves there was no overselling or duplication. Read `loadtest/README.md` before running it,
  and run it against staging.
- **Hardening**: per-account login lockout (5 failures, 15 minutes), 2FA codes work once, structured JSON logs with a
  request id on every line and in the `X-Request-ID` header, Sentry (no personal data), `/readyz`, GDPR export and erase
  per organization, `X-Frame-Options: DENY`, referrer policy, Django 5.2 (5.1 is out of support).
- **Deployment**: `deploy/` and `docker-compose.prod.yml` (nginx, 2 web replicas, worker, beat, Redis, optional local
  Postgres), zero-downtime rolling deploys, CI/CD in `.github/workflows/`, nightly backups to S3.
  The full setup and operations guide is `docs/RUNBOOK.md`.
