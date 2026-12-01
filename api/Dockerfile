# syntax=docker/dockerfile:1.7
# Build context: repository root (so the sample dataset can be bundled for demos).
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="asqa-api" \
      org.opencontainers.image.description="AI Security Questionnaire Assistant API" \
      org.opencontainers.image.source="https://github.com/switamariusz-engineerandAIresearch/ai-security-questionnaire-assistant" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ASQA_SAMPLE_DIR=/sample_data

WORKDIR /app
RUN groupadd --gid 10001 asqa && useradd --uid 10001 --gid asqa --no-create-home --shell /usr/sbin/nologin asqa

COPY api/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY api/alembic.ini ./alembic.ini
COPY api/alembic ./alembic
COPY api/app ./app
COPY sample_data /sample_data

USER asqa
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1

# Apply migrations, then serve. Run several replicas behind a load balancer in production.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --no-server-header"]
