# python-ingest service — file upload + webhook + syslog intake, normalization.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

COPY services/python-ingest/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/common  /app/services/common
COPY services/parsers /app/services/parsers
COPY services/python-ingest /app/services/python-ingest
COPY contracts /app/contracts

# --app-dir puts the service's own `app` package on sys.path; PYTHONPATH=/app
# makes the shared `services.*` packages importable.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "services/python-ingest"]
