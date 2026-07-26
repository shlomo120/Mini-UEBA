# Shared image for the syslog / snmp / windows-wec collectors.
# The specific listener is chosen via CMD in docker-compose.yml.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

COPY services/collectors/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/collectors /app/collectors

CMD ["python", "-m", "collectors.syslog"]
