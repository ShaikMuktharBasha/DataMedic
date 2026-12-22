FROM node:22-bookworm-slim AS web
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PORT=8000
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --no-create-home datamedic
COPY backend/ backend/
COPY --from=web /build/dist/ frontend/dist/
USER datamedic
EXPOSE 8000
CMD ["sh","-c","exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --limit-concurrency 24"]
