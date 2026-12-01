# FoodIQ production image: FastAPI app + headless Chromium for PDF reports.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FOODIQ_ENV=production FOODIQ_PDF_BROWSER=/usr/bin/chromium \
    DATABASE_URL=sqlite:////srv/foodiq/data/foodiq.db

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-dejavu-core curl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 foodiq

WORKDIR /srv/foodiq
COPY requirements.txt requirements-ai.txt ./
RUN pip install --no-cache-dir -r requirements.txt
ARG WITH_AI=false
RUN if [ "$WITH_AI" = "true" ]; then pip install --no-cache-dir -r requirements-ai.txt; fi

COPY backend ./backend
COPY frontend ./frontend
COPY data/source_evidence ./data/source_evidence
COPY data/claims ./data/claims
COPY data/assistant ./data/assistant
COPY scripts/ops ./scripts/ops
COPY docker/entrypoint.sh /usr/local/bin/foodiq-entrypoint
RUN chmod +x /usr/local/bin/foodiq-entrypoint && mkdir -p data archive && chown -R foodiq:foodiq /srv/foodiq

USER foodiq
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1
ENTRYPOINT ["foodiq-entrypoint"]
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
