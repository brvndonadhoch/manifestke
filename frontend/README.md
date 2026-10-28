# Manifest.KE: admin front end

React + Vite + TypeScript, Tailwind, TanStack Query, React Router. UI primitives in `src/components/ui`
are shadcn-style (hand-written, no Radix yet; Radix-based pieces such as menus and dialogs are added
when the form builder needs them).

    cd frontend
    npm install
    npm run dev          # http://localhost:5173
    npm test             # unit tests (time zones, slugs, error helpers)
    npm run typecheck
    npm run build

Run the Django API on http://127.0.0.1:8000 (`python manage.py runserver`). The Vite dev server proxies
`/api` to it, so the browser sees one origin and session cookies and CSRF work as they do in production.
Make sure `.env` has `CSRF_TRUSTED_ORIGINS=http://localhost:5173` and `FRONTEND_URL=http://localhost:5173`.

## What is in drop 1

Login (with 2FA prompt), registration, password reset, security (2FA) page, events list with search,
status filter and pagination, create and edit event (times entered in the event's own time zone, slug
availability check, unsaved-changes warning), cover image upload, publish / unpublish / duplicate / delete,
and the event sidebar. Forms, Dashboard and Participants are placeholders.

## Drop 2: form builder (`/events/:id/forms`)

- `src/form-renderer/`: types, validation rules (`validate.ts`) and the field renderer shared by the builder preview and
  the public registration page. It has no dependency on the admin app apart from the small input components.
- `src/builder/`: pure schema operations (`schemaOps.ts`, unit-tested), the sortable section editor (dnd-kit; the grip
  handle also works from the keyboard: Space, arrow keys, Space), per-field settings, live preview and version history.
- Saving sends `base_version`; a 409 means someone else saved first and offers to load their version.
- Field keys are generated once and never change, so renaming a label never orphans existing answers.

## Drop 3: public registration page (`/e/<slug>`)

A separate entry point (`public.html`, `src/public/`) so attendees never download admin code. In development the Vite
server serves it for `/e/*`; in production nginx will do the same. It reuses `form-renderer/` for fields and validation,
repeats the participant section per ticket, checks answers in the browser with the same rules as the server, uploads
files straight to S3, shows the Turnstile challenge when the API provides a site key, and keeps one `Idempotency-Key` per
form session so a retry can never register twice. `npm run build` now produces both bundles.

## Drop 4: participants, exports, dashboard

`/events/:id/participants`: search, status and check-in filters, pagination, one-click check-in, and an expandable panel per
participant (answers with labels, edit using the shared form renderer, buyer details, the order's other tickets, resend
ticket email, cancel). Export CSV / Excel runs in the background with the current filters and downloads when ready.
`/events/:id/dashboard`: totals, capacity bar and a registrations-per-day chart with a table alternative.
The public confirmation page now shows each ticket's QR code.
