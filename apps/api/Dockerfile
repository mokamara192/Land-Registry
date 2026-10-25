# ---------------------------------------------------------------------------
# SL-DLRBVP API — FastAPI
# PROTOTYPE image. Development configuration; not hardened for production.
# ---------------------------------------------------------------------------
# Pinned by digest (PR1-M10, reproducible builds). Python 3.13.16. Update the tag AND
# digest together, deliberately, and re-run the API gates.
FROM python:3.13-slim@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# curl is needed for the container HEALTHCHECK below.
# PR1-M8: WeasyPrint renders certificate PDFs with Pango/HarfBuzz; DejaVu is the
# bundled font family the certificate template names explicitly (ADR-0007).
RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        curl \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first so the layer caches independently of source changes.
COPY pyproject.toml ./
RUN pip install --no-cache-dir ".[dev]"

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY tests ./tests

# Run as a non-root user.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD curl --fail --silent http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
