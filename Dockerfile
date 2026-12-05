FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LINE_GUARD_DB=/var/lib/line-guard/line_guard.sqlite3 \
    LINE_GUARD_HEALTH_HOST=0.0.0.0 \
    LINE_GUARD_HEALTH_PORT=8080

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && node --version \
    && python -m pip install --no-cache-dir . \
    && python -m pip install --no-cache-dir 'psycopg[binary]>=3.2,<4'

RUN useradd --system --uid 10001 --create-home appuser \
    && mkdir -p /var/lib/line-guard \
    && chown -R appuser:appuser /app /var/lib/line-guard
USER appuser

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; port=os.getenv('PORT', '8080'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)"
CMD ["python", "-m", "line_guard.health_server"]
