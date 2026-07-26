# python-api service — internal query/BFF API for php-web.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

COPY services/python-api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY services/common    /app/services/common
COPY services/parsers   /app/services/parsers
COPY services/detection /app/services/detection
COPY services/python-api /app/services/python-api
COPY contracts /app/contracts

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "services/python-api"]
