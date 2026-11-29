# Vastum backend

FastAPI + PostgreSQL. Spec: `Functional Spec — Backend.md` (IDs BE-*).

## Run

```bash
# 1. Database — either Docker…
docker compose up -d db            # from the repo root
# …or a local Postgres (as a superuser):
#   CREATE ROLE vastum LOGIN PASSWORD 'vastum' CREATEROLE;
#   CREATE DATABASE vastum OWNER vastum;
#   CREATE DATABASE vastum_test OWNER vastum;
#   CREATE DATABASE source_db OWNER vastum;

# 2. App
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py     # http://localhost:8000/docs

# 3. Tests (TDD, Arrange/Act/Assert; names carry spec IDs)
uv run pytest
```

## Deploy on Render

`render.yaml` at the repo root is a Render Blueprint that creates the Postgres
database (`vastum-db`) and the web service (`vastum-api`, root dir `backend/`).

1. Render dashboard → **New → Blueprint** → pick this repo.
2. Fill in the `sync: false` secrets: `CORS_ORIGINS` (the Vercel frontend URL),
   `GEMINI_API_KEY`, `DASHBOARD_EMBED_URL`, `ANALYST_DB_PASSWORD`,
   `CONNECTION_ENCRYPTION_KEY` (a Fernet key, command in `render.yaml`).
3. Deploy. `scripts/start.sh` runs `alembic upgrade head` and then starts uvicorn on `$PORT`.
   The health check is `/api/v1/health`.

Notes:
- `DATABASE_URL` comes from the database's internal connection string. `postgres://` and
  `postgresql://` URLs are accepted and rewritten to `postgresql+psycopg://`.
- To run the seed or connect the analyst's dashboard from outside Render, use the database's
  **External** URL and add `?sslmode=require`.
- Keep the web service and the database in the same region so traffic uses the internal network.
- **Free plan limits:**
  - Free web services sleep after about 15 idle minutes. Jobs scheduled inside the app (the nightly AI run at 02:00 and the DB-link syncs) won't fire while it sleeps.
  - Free Postgres expires after 30 days.
  - For the demo, use a paid instance, or wake the service and trigger `POST /api/v1/ai/run` manually.
