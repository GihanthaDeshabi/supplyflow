# One recipe for all three services; docker-compose.yml passes the folder name in SERVICE.
# The build context is services/, because each service needs the shared library in common/.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

# Dependencies change rarely, so they get their own cached layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common ./common
RUN pip install --no-cache-dir --no-deps ./common

ARG SERVICE
COPY ${SERVICE} ./app-root
WORKDIR /srv/app-root

RUN useradd --system --uid 10001 supplyflow
USER supplyflow
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=6 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=2)"]

# Migrating at start is fine for one replica. With several, run it as a separate deploy step.
# Forwarded headers are trusted because only the gateway can reach this port.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --forwarded-allow-ips '*'"]
