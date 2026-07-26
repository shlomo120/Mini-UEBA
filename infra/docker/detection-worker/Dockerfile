# detection-worker — consumes stored normalized events, persists detections/
# evidence/correlation edges/entity rollups. See services/detection/worker.py.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

COPY services/detection/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/common    /app/services/common
COPY services/detection /app/services/detection
COPY contracts /app/contracts

# Correct module path: the package lives at /app/services/detection, so the
# entrypoint is services.detection.worker (the old CMD `detection.worker` did
# not resolve — that is the "missing module" the compose service pointed at).
CMD ["python", "-m", "services.detection.worker"]
