# syntax=docker/dockerfile:1
# One image for everything: the Django app (web, worker, beat, one-off commands) and the built front end,
# which deploy.sh copies into the volume nginx serves.
FROM node:22-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json* ./
# Reproducible when the lock file is committed (it should be); otherwise falls back to a plain install.
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd --create-home --uid 1000 app
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/ .
COPY --from=frontend /fe/dist /srv/frontend-dist
ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}
RUN SECRET_KEY=build-only python manage.py collectstatic --noinput && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["gunicorn", "-c", "gunicorn.conf.py", "config.wsgi:application"]
