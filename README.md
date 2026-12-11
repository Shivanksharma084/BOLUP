# Bol UP

Voice-first AI agent for Bhojpuri, Awadhi, Braj & Bundeli dialects.

## Quick Start

```bash
# 1. Clone and enter project
cd D:/claude/bolup

# 2. Copy environment template
cp .env.example .env
# Edit .env with your API keys

# 3. Start all services with Docker Compose
docker compose up --build -d

# 4. Verify
curl http://localhost:8000/health
```

## Services

| Service | Port | Description |
|---------|------|-------------|
| Backend API | 8000 | FastAPI application |
| Celery Worker | — | Background tasks |
| PostgreSQL + pgvector | 5432 | Primary database |
| Redis | 6379 | Celery broker & cache |
| Mock Government API | 8001 | Mock pension/grievance service |
| Frontend (optional) | 3000 | Vite dev server |
| Prometheus (monitoring) | 9090 | Metrics collection |
| Grafana (monitoring) | 3001 | Dashboards |

## Documentation

- [Setup Guide](docs/01-setup.md) — Complete installation and configuration
- [API Docs](http://localhost:8000/docs) — Interactive Swagger UI (when running)

## Project Structure

```
bolup/
├── app/                    # Backend application
│   ├── api/               # FastAPI routes
│   ├── core/              # Config, security, middleware
│   ├── db/                # Database session & models
│   ├── models/            # SQLAlchemy models
│   ├── services/          # Business logic (ASR, TTS, Agent, etc.)
│   └── main.py            # FastAPI app factory
├── mock_gov/              # Mock government API
├── frontend/              # React/Vite frontend (to be scaffolded)
├── data/                  # Benchmark data
├── tests/                 # Pytest suite
├── docs/                  # Documentation
├── requirements.txt       # Python dependencies
├── .env.example           # Environment template
├── docker-compose.yml     # Service orchestration
├── Dockerfile             # Backend container
└── bench_wer.py           # WER benchmark script
```

## Requirements

- Python 3.11+
- Node.js 20+ (for frontend)
- Docker 24+ & Docker Compose 2.20+
- PostgreSQL 15+ with pgvector (or use Docker)
- Redis 7+ (or use Docker)

## License

Internal project — Bol UP v1.0