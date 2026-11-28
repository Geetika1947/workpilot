# ==============================================================================
# File: Dockerfile
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Production container image for deploying WorkPilot to Google Cloud Run.
#     Installs Python dependencies from requirements.txt, copies application
#     modules, static/, and data/demo/, and binds Uvicorn to Cloud Run's $PORT.
# ==============================================================================

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY config.py gemini_client.py models.py auth.py storage.py inbox_parser.py extractor.py planner.py memory_agent.py google_connectors.py app.py ./
COPY static ./static
COPY data/demo ./data/demo

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}"]
