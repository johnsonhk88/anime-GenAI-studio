# Continuous workflow

Keep anime-GenAI-studio running day to day: Redis + BullMQ worker, API, UI. Jobs (VO, BGM, stills, mix) run in the background so chat does not block.

Always run backend commands from `backend/` so `.env`, `app`, and Alembic resolve. Postgres schema: [10-database.md](10-database.md).

## One-time setup

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

In `.env`:

```env
DEFAULT_MODE=hybrid
MOCK_PROVIDERS=true
DB_HOST=localhost
DB_PORT=5432
DB_NAME=anime_workflow
DB_USER=anime
DB_PASSWORD=anime
DB_SCHEMA=public
QUEUE_BACKEND=bullmq
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
QUEUE_NAME=workflow
QUEUE_CONCURRENCY=1
QUEUE_ATTEMPTS=3
```

`QUEUE_BACKEND=inline` runs jobs inside the API process (pytest default, or a first mock day with no Redis). For this guide use **bullmq**.

### 2. Redis

From the **repo root**:

```bash
docker compose up -d redis
docker compose ps
redis-cli ping    # PONG
```

Postgres (required for this loop; see [10-database.md](10-database.md)):

```bash
docker compose up -d postgres
cd backend && alembic upgrade head
```

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=anime_workflow
DB_USER=anime
DB_PASSWORD=anime
DB_SCHEMA=public
```

### 3. Frontend

```bash
cd frontend
npm install
```

---

## Every session — four terminals

| # | Where | Command |
|---|--------|---------|
| 1 | repo root | `docker compose up -d redis` |
| 2 | `backend/` | `source .venv/bin/activate && uvicorn app.main:app --reload --port 8000` |
| 3 | `backend/` | `source .venv/bin/activate && python -m app.worker` |
| 4 | `frontend/` | `npm run dev` |

Worker should print: `Worker listening on queue 'workflow'`.

UI: http://localhost:5173  
API docs: http://localhost:8000/docs

### Health

```bash
curl -s http://localhost:8000/health | python3 -m json.tool
curl -s http://localhost:8000/health/slots | python3 -m json.tool
```

With BullMQ up you want `"queue": { "backend": "bullmq", "redis": "ok", ... }`.

---

## Daily film loop

1. **New project** in the UI.
2. Send a brief, e.g. `Dark-fantasy 30s short, scarred swordsman vs temple spirit, rain, 16:9.`
3. The story is saved. Add or read people, places, and props. Picture, voice, and music jobs start only when you click their buttons.
4. Iterate on the step that owns the work. Picture buttons use the selected card's prompt. Chat keywords that still enqueue: `VO text: …`, `regen VO audio`, `BGM: …`, `mix`. Saying only "scene" or "prop" does not create a template card.
5. **Generate the spoken lines**, **Generate the music**, and **Combine into the film** enqueue those jobs. Cloud music calls reAPI Suno. Hybrid and local stay on `none` until you pin `reapi`.
6. Stop for the day: Ctrl+C API, worker, and UI. Leave Redis (and Postgres) up, or stop them too — the film lives in the database.
7. Next day: start the four terminals, open the same project from the rail.

Chat and uploads write the **same** project. Regenerating one VO line does not rebuild the whole film.

### Curl (no UI)

```bash
ID=$(curl -s -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{"title":"Temple short","mode":"hybrid"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

curl -s -X POST http://localhost:8000/api/projects/$ID/messages \
  -H "Content-Type: application/json" \
  -d '{"content":"Dark-fantasy 30s short, scarred swordsman vs temple spirit."}' | python3 -m json.tool

# Poll until jobs leave queued/running
curl -s http://localhost:8000/api/projects/$ID | python3 -m json.tool

curl -s -X POST http://localhost:8000/api/projects/$ID/jobs \
  -H "Content-Type: application/json" \
  -d '{"type":"mix"}'
```

Job types: `regen_vo_audio` | `regen_bgm` | `regen_scene_still` | `regen_object_still` | `mix`.

Single job: `GET /api/projects/{id}/jobs/{job_id}`.

---

## What each process does

```
UI / curl
  → FastAPI persists Job rows (status=queued)
  → BullMQ add on Redis queue `workflow`
  → returns immediately

python -m app.worker
  → pops jobs
  → same run_job() as inline mode
  → Job status done | failed (retries: QUEUE_ATTEMPTS)
```

SQLite/Postgres is the source of truth. Redis is only the broker.

---

## When something sticks

| Symptom | Cause | Fix |
|---------|--------|-----|
| Jobs stay `queued` | Worker not running | Terminal 3: `python -m app.worker` |
| `/health` `queue.redis` is `down` | Redis not up | `docker compose up -d redis` |
| POST jobs → 503 `queue unavailable` | Redis down at enqueue | Start Redis, click Regen again |
| Worker crashes on start | `QUEUE_BACKEND` / `REDIS_HOST` | Match `.env` to Compose Redis |
| No people after the story | The story no longer invents Hero or Key prop | Add a person, or Read this picture |
| Pytest wants Redis | Tests force `QUEUE_BACKEND=inline` | `cd backend && pytest tests/ -v` |

Port 6379 = Redis. 8000 = API. 5173 = UI. 5432 = optional Postgres.

---

## Later: live engines

Keep the four terminals. Set `MOCK_PROVIDERS=false` and add keys / local URLs. See [modes](02-modes-and-slots.md), [local engines](03-local-engines.md), [cloud](04-cloud-providers.md).

Restart uvicorn **and** the worker after changing `.env`.

GPU-heavy video: keep `QUEUE_CONCURRENCY=1`.
