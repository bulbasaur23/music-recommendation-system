# Segue's API: one image with the API, ffmpeg and the pinned CLAP model. The React site is
# published to Azure Static Web Apps on its own (Task 11), so it isn't in here: the API
# answers /robots.txt with `Disallow: /`, and crawlers don't wake it.
# Built for linux/amd64 by .github/workflows/deploy.yml (Azure Container Apps);
# `docker build -t segue:local .` builds for this machine's platform to try it locally.
#
# Three stages, so the final image carries no uv and no build caches:
#   deps    -> backend/.venv (exact versions from uv.lock)
#   model   -> the pinned CLAP files (depends only on the venv, the script and the settings)
#   runtime -> slim Python + ffmpeg + the results above + the code, run as a non-root user
# Layers are ordered so a code-only change rebuilds and ships only the code layer: the
# venv (~2.5 GB) and the model (~0.6 GB) layers stay the same, on disk and in the registry.

# ---- 1. Python dependencies ---------------------------------------------------------
FROM python:3.11-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
# Only changes when uv.lock does (the project itself is virtual: nothing else to install)
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-dev

# ---- 2. The CLAP model ---------------------------------------------------------------
FROM deps AS model
# Just what the script needs (the settings hold the pinned revision), not the whole backend
COPY backend/scripts/fetch_clap.py scripts/
COPY backend/app/__init__.py app/
COPY backend/app/core/ app/core/
RUN HF_HOME=/app/hf .venv/bin/python scripts/fetch_clap.py /app/hf/hub

# ---- 3. Runtime ----------------------------------------------------------------------
FROM python:3.11-slim AS runtime
# ffmpeg decodes previews and uploads; curl answers the health check
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 segue
COPY --from=deps --chown=segue:segue /app/backend/.venv /app/backend/.venv
COPY --from=model --chown=segue:segue /app/hf /app/hf
# The code last: the only layer most releases change
COPY --chown=segue:segue backend/ /app/backend/

ENV PATH="/app/backend/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/hf \
    HF_HUB_OFFLINE=1 \
    NUMBA_CACHE_DIR=/tmp/numba \
    MUSICREC_ENVIRONMENT=production \
    MUSICREC_LOG_JSON=true \
    MUSICREC_CLAP_NUM_THREADS=2

WORKDIR /app/backend
USER segue
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

# ONE worker: the analysis cache, the gate and the visitor limits live in this process.
# Proxy headers are handled by the app (MUSICREC_TRUSTED_PROXIES = Azure's ingress only), not uvicorn.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers"]
