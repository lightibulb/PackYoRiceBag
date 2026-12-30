# PackYoRiceBag application image (D11 deployment artifact).
# Build from repository root:
#   docker build -t pyrb:local .
# Production runs this image as non-root; secrets are injected at runtime.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system pyrb \
    && useradd --system --gid pyrb --no-create-home --home-dir /app \
       --shell /bin/sh pyrb \
    && mkdir -p /app/.ssh \
    && chmod 0700 /app/.ssh \
    && chown pyrb:pyrb /app/.ssh

WORKDIR /app/backend

# Production installs runtime-only locked dependencies (same exact pins as the
# CI lock, minus test/lint/audit tools); install the package without re-resolving
# dependencies so the image matches the locked versions.
COPY backend/requirements.prod.lock backend/pyproject.toml /app/backend/
COPY backend/src /app/backend/src
COPY backend/alembic /app/backend/alembic
COPY backend/alembic.ini /app/backend/alembic.ini
COPY scripts/provision_ci_roles.py /app/scripts/provision_ci_roles.py
COPY scripts/purge_import_payloads.py /app/scripts/purge_import_payloads.py
COPY scripts/record_ops_heartbeat.py /app/scripts/record_ops_heartbeat.py
COPY scripts/render_entrypoint.py /app/scripts/render_entrypoint.py

RUN pip install --no-cache-dir -r /app/backend/requirements.prod.lock \
    && pip install --no-cache-dir --no-deps /app/backend \
    && chown -R pyrb:pyrb /app

USER pyrb

EXPOSE 8000

# Default command delegates to the entrypoint adapter: on Render it selects the
# service role/port ($PORT, proxy headers); elsewhere it preserves the safe
# loopback-only single worker. Compose still overrides the command explicitly.
CMD ["python", "/app/scripts/render_entrypoint.py", "default"]
