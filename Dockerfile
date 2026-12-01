# Area B: build the frontend once; only the built files go into the final image.
FROM node:22-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

FROM python:3.12-slim

# libEGL and libGLES are needed by the MediaPipe runtime on Linux.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libegl1 libgles2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY backend ./backend
COPY scripts ./scripts
COPY schemas ./schemas
RUN pip install --no-cache-dir .

COPY --from=frontend /src/dist ./frontend/dist

# Git commit of this build, recorded in every pose run (spec 7.4).
ARG CODE_VERSION=unknown
ENV POSTURE_LAB_CODE_VERSION=${CODE_VERSION}

ENV POSTURE_LAB_DATA_DIR=/data \
    POSTURE_LAB_MODELS_DIR=/models \
    POSTURE_LAB_FRONTEND_DIST=/app/frontend/dist

# Run as an unprivileged user that owns only the data and model folders.
RUN useradd --create-home --uid 10001 posturelab \
    && mkdir -p /data /models \
    && chown posturelab:posturelab /data /models
USER posturelab

EXPOSE 8000
CMD ["sh", "-c", "python -m scripts.fetch_models && uvicorn --factory backend.main:create_app --host 0.0.0.0 --port 8000"]
