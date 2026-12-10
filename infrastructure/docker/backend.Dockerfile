FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY data_engine ./data_engine
COPY ml_engine ./ml_engine
COPY ai_agent ./ai_agent
COPY monitoring ./monitoring
COPY scripts ./scripts
COPY alembic.ini ./alembic.ini

RUN mkdir -p /app/data/raw /app/data/processed /app/models/artifacts /app/mlruns

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python scripts/seed_and_train.py && uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
