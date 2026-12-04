# AgriSense — single container: React build served by the Flask API (gunicorn)
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY ml/ ml/
COPY knowledge/ knowledge/
COPY data/features/ data/features/
COPY --from=web /web/dist frontend/dist
EXPOSE 5055
# AGRISENSE_SECRET must be set in production; DATA_GOV_IN_KEY is optional (live mandi prices)
CMD ["gunicorn", "--chdir", "backend", "--worker-class", "gthread", "--threads", "8", "-w", "2", "-b", "0.0.0.0:5055", "--timeout", "120", "app:app"]
