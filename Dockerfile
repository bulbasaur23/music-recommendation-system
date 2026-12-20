# Segue: one image with the API, the built React site, ffmpeg and the pinned CLAP model.
# Built for linux/arm64 by .github/workflows/deploy.yml (the Oracle server is ARM);
# `docker build -t segue:local .` builds for this machine's platform to try it locally.
#
# Three stages, so the final image carries no Node, no uv and no build caches:
#   site    -> frontend/dist (npm ci + vite build)
#   deps    -> backend/.venv (exact versions from uv.lock) + the CLAP model files
#   runtime -> slim Python + ffmpeg + the two results above, run as a non-root user

# ---- 1. The React site ---------------------------------------------------------------
FROM node:24-slim AS site
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Python dependencies and the CLAP model ---------------------------------------
FROM python:3.11-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
# Dependencies first (a layer that only changes when uv.lock does), then the code
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-dev
COPY backend/ ./
RUN uv sync --locked --no-dev
# The pinned revision from Settings, safetensors only; the app loads it offline
RUN HF_HOME=/app/hf .venv/bin/python scripts/fetch_clap.py /app/hf/hub

# ---- 3. Runtime ----------------------------------------------------------------------
FROM python:3.11-slim AS runtime
# ffmpeg decodes previews and uploads; curl answers the health check
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 segue
COPY --from=deps --chown=segue:segue /app/backend /app/backend
COPY --from=deps --chown=segue:segue /app/hf /app/hf
COPY --from=site --chown=segue:segue /app/frontend/dist /app/frontend/dist

ENV PATH="/app/backend/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/hf \
    HF_HUB_OFFLINE=1 \
    NUMBA_CACHE_DIR=/tmp/numba \
    MUSICREC_ENVIRONMENT=production \
    MUSICREC_LOG_JSON=true \
    MUSICREC_FRONTEND_DIST=/app/frontend/dist \
    MUSICREC_CLAP_NUM_THREADS=2

WORKDIR /app/backend
USER segue
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

# ONE worker: the analysis cache, the gate and the visitor limits live in this process.
# Proxy headers are handled by the app (MUSICREC_TRUSTED_PROXIES = Caddy only), not uvicorn.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers"]
