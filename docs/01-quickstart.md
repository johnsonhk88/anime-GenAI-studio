# Quickstart

Path A (mocks + studio) first. No GPU, no API keys.

## 1. Postgres

From the **repo root**:

```bash
docker compose up -d postgres
```

## 2. Backend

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
```

No `DATABASE_URL`. Schema: [10-database.md](10-database.md).

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Uvicorn also applies Alembic on Postgres boot. Use **8000**, not 800.

http://localhost:8000/docs

```bash
curl -s http://localhost:8000/health
curl -s http://localhost:8000/health/slots | python3 -m json.tool
```

Hybrid slots should be `openrouter` / `vllm_omni` / `minimax_h3` / `qwen3_tts` with `mock_providers: true`. That JSON is engine routing — not Gemini/Veo.

The coordinator may fail to start without an LLM; **workflow chat still works**.

## 3. Frontend (anime-GenAI-studio)

```bash
cd frontend
npm install
npm run dev
```

http://localhost:5173 — Vite proxies `/api` to `:8000`.

1. **New project**
2. **Story** — write the short. This saves the text. It does not create Hero or Key prop.
3. **Characters and places** — add a person, place, or prop, or read an uploaded picture. Write that card's prompt, then make its picture.
4. **Shot image** — add a shot and make its picture. **Shot video** makes the clip.
5. **Voice**, **Music**, then **Final film**.
6. Feature list by code change: [11-updates.md](11-updates.md).

Same thing via curl: [08-workflow.md](08-workflow.md).

Jobs run **in-process** with `QUEUE_BACKEND=inline`. Redis worker: [09-continuous-workflow.md](09-continuous-workflow.md).

## 4. Tests

```bash
cd backend
source .venv/bin/activate
pytest tests/ -v
```

Pytest forces mocks and a temp SQLite file (`DB_ENGINE=sqlite`). It does not use Docker Postgres.

## 5. Optional: engine smoke (not required for chat)

```bash
python3 - <<'PY'
from app.services.mode_factory import resolve_slots
from app.agents.tools.analysis import analyze_anime_clip
print(resolve_slots("hybrid").to_dict())
print(analyze_anime_clip("/tmp/anime.mp4", "hybrid")["provider"])
PY
```

## 6. Optional: Deep Agents `/generate`

Needs a live coordinator LLM. **Blocking.** Prefer anime-GenAI-studio.

```bash
curl -s -X POST http://localhost:8000/generate \
  -H "Content-Type: application/json" \
  -d '{"clip_path": "/tmp/anime.mp4", "mode": "hybrid", "max_iterations": 1}'
```

503 means the agent was not built — use `/api/projects` instead.

## 7. Next

- Database / DBeaver: [10-database.md](10-database.md)
- Keep it running (Redis + worker): [09-continuous-workflow.md](09-continuous-workflow.md)
- Film objects and jobs: [08-workflow.md](08-workflow.md)
- Real reAPI / Google AI Studio / Seedance / GPT Image: [04-cloud-providers.md](04-cloud-providers.md)
- Local Omni / vLLM: [03-local-engines.md](03-local-engines.md)

Notebooks in `backend/notebooks/` only probe engines. They are not the product.
