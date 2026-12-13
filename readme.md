# anime-GenAI-studio

Brief a live-action short in **Director chat**, lock **characters / scenes / objects / VO / BGM**, generate **per-shot stills and clips**, then **mix**. Upload anime stills or clips as reference.

> **Repo**: https://github.com/johnsonhk88/anime-GenAI-studio

**Status**: anime-GenAI-studio is usable with mocks (brief → bible → stills/clips placeholders → VO WAV → BGM silence → mix plan). GPU/cloud engines are adapters. Two switches decide what runs: `MOCK_PROVIDERS=true` (dry run, no keys or GPUs) and `DEFAULT_MODE` (`local` / `cloud` / `hybrid`). `backend/.env.example` ships **live** (`MOCK_PROVIDERS=false`); for the first no-key run set it to `true` — see [Configuration](#configuration-env).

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
# Edit .env before boot. First run without keys/GPUs: MOCK_PROVIDERS=true
# Live engines: pick a recipe under Configuration below.
alembic upgrade head          # also runs on uvicorn boot
uvicorn app.main:app --reload --port 8000
```

http://localhost:8000/docs · http://localhost:8000/health

`.env` is read from the process working directory, so start uvicorn from `backend/`. A bare copy of `.env.example` is **live hybrid**: it needs `OPENROUTER_API_KEY` at boot (startup exits with a boxed "Missing API Key" error) and stills/clips/VO need the local engines in recipe B. Boot success does not mean the local engines are reachable.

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

## Configuration: `.env`

One template: [`backend/.env.example`](backend/.env.example) → copy to `backend/.env`. Two independent switches:

| Switch | Values | Meaning |
|--------|--------|---------|
| `MOCK_PROVIDERS` | `true` / `false` | `true` = dry run (no provider HTTP; structured placeholder stills/clips/VO/BGM). `false` = call real engines. |
| `DEFAULT_MODE` | `local` / `cloud` / `hybrid` | Engine bundle for **new** projects. Unknown values fall back to `hybrid`. |

Only the keys for **active** slots are validated at boot. A missing key stops uvicorn with a boxed `Missing API Key` error — that is configuration, not a crash.

### Pick your situation

| Situation | `MOCK_PROVIDERS` | `DEFAULT_MODE` | Keys to add | Must be running |
|-----------|------------------|----------------|-------------|-----------------|
| Studio demo, no keys / no GPU | `true` | `hybrid` (any) | none | Postgres |
| Real chat + local stills/clips/VO | `false` | `hybrid` | `OPENROUTER_API_KEY` | Postgres, vLLM-Omni `:8091`, ComfyUI `:8188` |
| Fully offline | `false` | `local` | none | Postgres, LM Studio `:1234`, vLLM-Omni `:8091`, ComfyUI `:8188` |
| Paid cloud end-to-end | `false` | `cloud` | `OPENROUTER_API_KEY` + `REAPI_API_KEY` | Postgres |
| Cheap LLM + paid stills, local clips | `false` | `hybrid` + `IMAGE_PROVIDER=reapi` | `OPENROUTER_API_KEY` + `REAPI_API_KEY` | Postgres, vLLM-Omni `:8091`, ComfyUI `:8188` |

Mode defaults:

| Mode | LLM | Image | Video | TTS |
|------|-----|-------|-------|-----|
| **local** | LM Studio (`:1234`) | vLLM-Omni Qwen-Image (`:8091`) | MiniMax H3 (ComfyUI `:8188`) | Qwen3-TTS (`:8091`) |
| **cloud** | OpenRouter | reAPI (GPT Image 2.5 Flare) | reAPI (Seedance 2.0 Fast) | reAPI (Speech 2.8 Turbo) |
| **hybrid** (default) | OpenRouter (cheap LLM) | vLLM-Omni Qwen-Image | MiniMax H3 (local video) | Qwen3-TTS |

**Why hybrid:** token APIs are cheap, clip APIs are not. Hybrid keeps chat/prompts in the cloud and renders pixels locally. Use `cloud` when you want reAPI stills/clips/VO and will pay for them. See [docs/02-modes-and-slots.md](docs/02-modes-and-slots.md).

### How a run picks engines

1. Each project stores its `mode` plus optional per-slot provider/model pins. New projects use the mode selected in the UI (or `DEFAULT_MODE` when the API is called without one).
2. For a slot with no project pin, env overrides beat the mode default: `LLM_PROFILE`, `IMAGE_PROVIDER`, `VIDEO_PROVIDER`, `TTS_PROFILE`. Empty = mode default.
3. A project pin beats both. Change it with `PATCH /api/projects/{id}`; changing `mode` clears the pins.
4. `TTS_ENABLED=false` is the same as `TTS_PROFILE=none`.

### Which key enables what

| Key | Enables | When you need it |
|-----|---------|------------------|
| `OPENROUTER_API_KEY` | `openrouter` LLM; Seedance via OpenRouter | `hybrid` / `cloud` boot |
| `REAPI_API_KEY` (alias `REAPI_KEY`) | reAPI image + video + TTS | `DEFAULT_MODE=cloud`, or a slot override to `reapi` |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Google AI Studio image (`nano_banana_2`) + video (`gemini_omni`) | slot override; `GEMINI_API_KEY` wins |
| `OPENAI_API_KEY` | `gpt_image_2` + `openai_speech` | slot override |
| `XAI_API_KEY` | `grok` LLM | `LLM_PROFILE=grok` |
| `OPENCODE_API_KEY` | `opencode_go` LLM | `LLM_PROFILE=opencode_go` |
| `GITHUB_TOKEN` | `github_copilot` LLM | `LLM_PROFILE=github_copilot` |
| `STRATA_API_KEY` | `strata` LLM | `LLM_PROFILE=strata` |
| *none* | `lmstudio`, `vllm`, `vllm_omni`, `sglang`, `ollama`, `comfyui`, `minimax_h3`, `ltx_2.5`, `qwen3_tts`, `cosyvoice3` | `local` mode or local overrides |

`SEEDANCE_BACKEND=direct` is the exception: it needs `SEEDANCE_BASE_URL` + `SEEDANCE_API_KEY` instead of the OpenRouter key.

### Recipes

**A — No keys, no GPU (start here):**

```env
DEFAULT_MODE=hybrid
MOCK_PROVIDERS=true
# DB_* defaults already match compose Postgres
```

**B — Hybrid live: cheap OpenRouter LLM + local vLLM-Omni / ComfyUI:**

```env
DEFAULT_MODE=hybrid
MOCK_PROVIDERS=false
OPENROUTER_API_KEY=sk-or-...
# defaults: llm=openrouter, image=vllm_omni (:8091), video=minimax_h3 (ComfyUI :8188), tts=qwen3_tts (:8091)
# start vLLM-Omni and ComfyUI first, or stills/clips/VO jobs fail
```

**C — Fully cloud (paid):**

```env
DEFAULT_MODE=cloud
MOCK_PROVIDERS=false
OPENROUTER_API_KEY=sk-or-...
REAPI_API_KEY=sk-...
```

**D — Common swaps (add to B or C):**

```env
# Google AI Studio instead of reAPI / Omni
IMAGE_PROVIDER=nano_banana_2
VIDEO_PROVIDER=gemini_omni
GEMINI_API_KEY=...

# Seedance 2.5 clips through OpenRouter
VIDEO_PROVIDER=seedance_2.5
SEEDANCE_BACKEND=openrouter

# Reference-image stills (identity from an uploaded still)
IMAGE_PROVIDER=gpt_image_2
OPENAI_API_KEY=...

# No voice-over
TTS_PROFILE=none
```

### Infrastructure (independent of engines)

No `DATABASE_URL` or `REDIS_URL`. Defaults below match `docker-compose.yml`.

| Group | Vars |
|-------|------|
| Postgres | `DB_HOST` `DB_PORT` `DB_NAME` `DB_USER` `DB_PASSWORD` `DB_SCHEMA` |
| Queue | `QUEUE_BACKEND=inline\|bullmq` · `REDIS_HOST` `REDIS_PORT` `REDIS_DB` `REDIS_USERNAME` `REDIS_PASSWORD` |
| Storage | `STORAGE_BACKEND=local\|s3` · `S3_ENDPOINT_URL` `S3_BUCKET` `S3_ACCESS_KEY` `S3_SECRET_KEY` |
| Product | `MOCK_PROVIDERS` `DEFAULT_MODE` `MAX_PIPELINE_ITERATIONS` |

Postgres versioning: [docs/10-database.md](docs/10-database.md). Queue worker: [docs/09-continuous-workflow.md](docs/09-continuous-workflow.md).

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
| 1234 | LM Studio (`local` mode) |
| 8091 | vLLM-Omni images + TTS (`local`, `hybrid`) |
| 8188 | ComfyUI video (`local`, `hybrid`) |

`hybrid` and `local` need `8091` + `8188` running (`local` also `1234`); `cloud` needs no local engine ports.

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
