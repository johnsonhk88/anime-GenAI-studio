# anime-GenAI-studio

Brief a live-action short in **Director chat**, lock **characters / scenes / objects / VO / BGM**, generate **per-shot stills and clips**, then **mix**. Upload anime stills or clips as reference.

> **Repo**: https://github.com/johnsonhk88/anime-GenAI-studio

**Status**: anime-GenAI-studio is usable with mocks (brief → bible → stills/clips placeholders → VO WAV → BGM silence → mix plan). GPU/cloud engines are adapters. Keep `MOCK_PROVIDERS=true` until keys and local engines are wired.

---

## Architecture

| Layer | What it is | Where |
|-------|------------|--------|
| **Studio (product)** | Projects, director chat, storyboard filmstrip, preview, VO/BGM, mix | `frontend/` + `backend/app/api/` + `backend/app/workflow/` |
| **Data** | Postgres (`DB_*`) + Alembic; object store local or S3/MinIO | `backend/app/db/` + `backend/app/services/storage/` |
| **Queue** | Inline jobs, or Redis + BullMQ worker | `backend/app/queue/` |
| **Engines** | OpenAI-compatible LLM, image, video, TTS, music stub | `backend/app/services/` + mode slots |

Chat and uploads write the **same** project. Regen is per asset (one shot, one VO line, new BGM), not one giant `/generate`.

```
Chat brief  and/or  drop refs on the stage
        ↓
Storyboard panels (filmstrip)
        ↓
Characters · Scenes · Objects  (bible)
        ↓
Per-shot still → clip
VO text → VO audio (TTS)
BGM cue → score bed (silent WAV until a music model)
        ↓
Mix: picture + VO + ducked BGM
```

---

## Prerequisites

- Python 3.12+, Node 20+, Docker (Postgres; Redis/MinIO optional)
- Free **8000** (API) and **5173** (UI). Do not bind the API to port 800 (permission denied).

---

## Start

From the **repo root**:

```bash
docker compose up -d postgres
```

**Terminal 1 — API** (`backend/` so `.env` loads):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# MOCK_PROVIDERS=true
# DB_* already match compose Postgres
alembic upgrade head          # also runs on uvicorn boot
uvicorn app.main:app --reload --port 8000
```

http://localhost:8000/docs · http://localhost:8000/health

**Terminal 2 — UI:**

```bash
cd frontend
npm install && npm run dev
```

http://localhost:5173 — Vite proxies `/api` to `:8000`.

### First short

1. **New project**
2. Send a brief in **Director**, e.g. `Dark-fantasy 30s short: scarred swordsman vs temple spirit, rain, 16:9.`
3. Filmstrip fills. Pick a shot → **Generate still** / **Generate clip**
4. Drop a reference still on the stage, or **Upload ref**
5. **Regen VO** · **Regen BGM** · **Mix**
6. Pipeline dots: brief → bible → still → clip → vo → bgm → mix

Jobs run in-process (`QUEUE_BACKEND=inline`). Background jobs: [docs/09-continuous-workflow.md](docs/09-continuous-workflow.md) (Redis + worker).

Tests: `cd backend && pytest tests/ -v`

---

## Config cheatsheet

No `DATABASE_URL` or `REDIS_URL`. Copy [`backend/.env.example`](backend/.env.example).

| Group | Vars |
|-------|------|
| Postgres | `DB_HOST` `DB_PORT` `DB_NAME` `DB_USER` `DB_PASSWORD` `DB_SCHEMA` |
| Redis | `REDIS_HOST` `REDIS_PORT` `REDIS_DB` `REDIS_PASSWORD` `REDIS_CLUSTER_MODE` `REDIS_TLS_*` |
| Storage | `STORAGE_BACKEND=local\|s3` · `S3_ENDPOINT_URL` `S3_BUCKET` `S3_ACCESS_KEY` `S3_SECRET_KEY` |
| Product | `MOCK_PROVIDERS` `DEFAULT_MODE` `QUEUE_BACKEND` |

Postgres versioning: [docs/10-database.md](docs/10-database.md).

MinIO in compose is on **9100** (API) / **9101** (console) so it does not collide with another service on 9000. `STORAGE_BACKEND=local` does not need MinIO.

---

## Ports

| Port | What |
|------|------|
| 5173 | anime-GenAI-studio UI |
| 8000 | This API (`uvicorn`). Also default **text** vLLM — do not run both on 8000 |
| 5432 | Postgres |
| 6379 | Redis |
| 9100 / 9101 | MinIO S3 + console |
| 1234 | LM Studio |
| 8091 | vLLM-Omni |
| 8188 | ComfyUI |

---

## Service modes (mocks off)

**Hybrid** = inexpensive online LLM + **local video** (reAPI / Gemini Omni / Seedance stay on `cloud` because clip APIs dominate cost).

`LLM_PROFILE` / `IMAGE_PROVIDER` / `VIDEO_PROVIDER` / `TTS_PROFILE` override any cell. [docs/02-modes-and-slots.md](docs/02-modes-and-slots.md)

| Mode | LLM | Image | Video | TTS |
|------|-----|-------|-------|-----|
| **local** | LM Studio | vLLM-Omni Qwen-Image | MiniMax H3 | Qwen3-TTS |
| **cloud** | OpenRouter | reAPI (GPT Image 2.5 Flare) | reAPI (Seedance 2.0 Fast) | reAPI (Speech 2.8 Turbo) |
| **hybrid** (default) | OpenRouter (cheap LLM) | vLLM-Omni Qwen-Image | MiniMax H3 (local video) | Qwen3-TTS |

---

## Docs

| Guide | Read when |
|-------|-----------|
| [Quickstart](docs/01-quickstart.md) | Install, studio, mocks, tests |
| [Database](docs/10-database.md) | `DB_*`, Alembic, DBeaver |
| [Workflow](docs/08-workflow.md) | Chat, boards, jobs, storage |
| [Continuous workflow](docs/09-continuous-workflow.md) | Redis, BullMQ worker |
| [HTTP API](docs/06-api.md) | `/api/projects`, `/api/media`, `/generate` |
| [Modes and slots](docs/02-modes-and-slots.md) | Engine routing |
| [Local engines](docs/03-local-engines.md) | LM Studio, vLLM, Omni, SGLang, Strata, Comfy |
| [Cloud providers](docs/04-cloud-providers.md) | OpenRouter, reAPI, Google AI Studio, Seedance, GPT Image 2 |
| [MCP](docs/05-mcp.md) | OpenCode tools |
| [Troubleshooting](docs/07-troubleshooting.md) | Keys, ports, empty DB, MinIO 9000 clash |
| [Env](backend/.env.example) | Every variable |
| [Frontend](frontend/README.md) | Vite + React + Tailwind + shadcn |

Index: [docs/README.md](docs/README.md)

---

## Layout

```
frontend/                     anime-GenAI-studio (Vite, React 19, Tailwind, shadcn)
backend/app/api/             workflow REST + /api/media
backend/app/workflow/        director, actions, jobs, mix
backend/app/queue/           Redis/BullMQ enqueue + worker
backend/app/db/               SQLAlchemy models
backend/alembic/              schema versions
backend/app/services/storage/ local + S3 object store
backend/app/services/         llm / image / video / tts / music
backend/app/agents/           optional Deep Agents coordinator
docs/
docker-compose.yml            Postgres + Redis + MinIO (9100/9101)
```

---

## Roadmap

- **Now**: studio UI; Postgres `DB_*` + Alembic; local/S3 storage; mock stills/VO/BGM; per-shot jobs
- **Next**: real BGM model; live MiniMax/Seedance files in the preview; lock/edit in inspector
- **Later**: auth, Docker app image, richer canvas

---

**Author**: Johnson (Chong Kit Sang) · [johnsonhk88](https://github.com/johnsonhk88) · Started July 2026
