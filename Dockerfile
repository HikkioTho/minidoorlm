# OpenDoor: React app + FastAPI in one container.
# Stage 1 builds the React app; stage 2 runs the API, which also serves it.

FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENDOOR_ENV=public_beta
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Run as an unprivileged user; it owns only the runtime folder it writes to.
RUN useradd --create-home --uid 10001 opendoor \
    && mkdir -p /app/runtime \
    && chown -R opendoor /app/runtime
USER opendoor

EXPOSE 8000
# --no-access-log: request lines never reach the host's logs at all.
CMD ["sh", "-c", "uvicorn backend_api:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
