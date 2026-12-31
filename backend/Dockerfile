FROM python:3.11-slim

WORKDIR /app

# System deps for psycopg2 and scipy
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY . .

EXPOSE 5000

ENV FLASK_APP=run.py

# Gunicorn: 1 worker for t3.micro (1GB RAM) — 2 workers OOM on CSV load.
# Threads share that memory, so one slow request no longer blocks every visitor.
# Timeout 300s allows lazy catalog + ML model loading on first request
CMD ["gunicorn", "run:application", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "1", \
     "--worker-class", "gthread", \
     "--threads", "4", \
     "--preload", \
     "--timeout", "300", \
     "--access-logfile", "-"]
