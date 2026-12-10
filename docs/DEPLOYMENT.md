# PROPHECY AI — Deployment & Operations Guide

## 1. Local Development (Standalone Python + Vite)

### Backend & ML Setup
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_and_train.py
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Background Worker (APScheduler)
```powershell
.\.venv\Scripts\python.exe -m monitoring.worker
```

### Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```

## 2. Docker Compose Deployment (PostgreSQL + PostGIS + Backend + Worker + Frontend)

1. Copy `.env.example` to `.env` and replace all placeholder secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`, optional API keys).
2. Start core stack:
```bash
docker compose up --build -d
```
3. Optional MLflow UI service:
```bash
docker compose --profile mlflow up -d
```

## 3. Database Backups & Migrations

- Create migration: `alembic revision --autogenerate -m "<message>"`
- Apply migrations: `alembic upgrade head`
- Backup SQLite / PostgreSQL: run `scripts/backup_db.ps1` (Windows) or `scripts/backup_db.sh` (Linux/Docker).

## 4. Production Hardening Checklist

- Set `ALLOW_SYNTHETIC_DEMO_DATA=false` once live connectors supply verified production datasets.
- Replace `SECRET_KEY` with a 64-char cryptographic random hex string.
- Restrict `CORS_ORIGINS` to the production frontend origin.
- Terminate TLS via reverse proxy (Nginx/ALB/Cloudflare) in front of `frontend` and `backend`.
