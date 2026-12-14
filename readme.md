# anime-GenAI-studio

Walk a short through seven named steps: **Story**, **Characters and places**, **Shot image**, **Shot video**, **Voice**, **Music**, and **Final film**. Each step has its own chat, prompt, upload, and preview. Generated pictures are kept as versions.

> **Repo**: https://github.com/johnsonhk88/anime-GenAI-studio

## Update — 14 December 2026

The old studio invented Hero, Shadow Spirit, and Key prop, and a new picture replaced the last one. That is gone.

| Update | Context |
|--------|---------|
| Named steps | Pages are Story, Characters and places, Shot image, Shot video, Voice, Music, and Final film. The name is the function, not film jargon. |
| Person, place, prop | A person can appear in a shot. A place is a location. A prop is an object. You name them, or a picture reading names them. No Hero, Shadow Spirit, or Key prop template. |
| One prompt per card | Select a card and write its prompt. Make character pictures, Make place pictures, and Make prop pictures use that card's prompt. |
| Kept pictures | A remake adds a version. It does not delete the previous file. Preview a version and choose which one is current. Shot images and shot videos do the same. |
| Step uploads | An upload belongs to the step you are on. It can be opened, ticked as a reference, and deleted. |
| Delete project | One button in the rail removes the project rows and its objects. |
| Read a picture | Image bytes go to the chat model. The reply can fill the story or the cards. It does not start a paid picture job. |
| API trace | Each call logs method, path, status, and time. A provider call adds profile, model, task id, credits, and whether references were sent. Keys are not logged. |
| Music engine | Cloud **Generate the music** calls reAPI `POST /audio/generations`. Models: `suno-music` (default score, two takes), `suno-sounds` (short bed), `mureka-v9-song`, `seed-audio-1-5-text-to-audio`. Instrumental by default. Hybrid and local stay on `none` until you pin `reapi`. Mock still writes silence. |
| Cloud references | reAPI image and video jobs copy each ticked picture to a public `https://files.catbox.moe/…` URL and send that. Data URLs are rejected. A `*.trycloudflare.com` host often does not resolve on their fetcher. Local engines do not use this. |

Code-by-code detail: [docs/11-updates.md](docs/11-updates.md).

**Status**: usable with mocks, and with cloud engines when keys are set. Cloud music is a real reAPI audio call. Hybrid and local music stay off until you pin `reapi`. reAPI image and video jobs publish ticked references themselves. Other cloud providers still need `S3_PUBLIC_BASE_URL` or a tunnel. Two switches decide what runs: `MOCK_PROVIDERS=true` (dry run, no keys or GPUs) and `DEFAULT_MODE` (`local` / `cloud` / `hybrid`). `backend/.env.example` ships **live** (`MOCK_PROVIDERS=false`); for the first no-key run set it to `true` — see [Configuration](#configuration-env).

---

## Architecture

| Layer | What it is | Where |
|-------|------------|--------|
| **Studio (product)** | Seven named steps, per-card prompts, versioned pictures, per-step uploads | `frontend/` + `backend/app/api/` + `backend/app/workflow/` |
| **Data** | Postgres (`DB_*`) + Alembic; object store local or S3/RustFS | `backend/app/db/` + `backend/app/services/storage/` |
| **Queue** | Inline jobs, or Redis + BullMQ worker | `backend/app/queue/` |
| **Engines** | LLM, image, video, voice, and music (reAPI Suno, Mureka, Seed Audio) | `backend/app/services/` + mode slots |

Chat and uploads write the **same** project. Regen is per asset (one shot, one VO line, new BGM), not one giant `/generate`.

```
Story
        ↓
Characters and places   (one prompt and one picture per person, place, and prop)
        ↓
Shot image → Shot video
        ↓
Voice
Music                       (cloud: reAPI audio; hybrid/local: off until pinned)
        ↓
Final film                  (picture + voice + ducked music)
```

---

## Prerequisites

- Python 3.12+, Node 20+, Docker (Postgres; Redis/RustFS optional)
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
2. **Story** — write what the short is about. This does not create Hero, Shadow Spirit, or Key prop.
3. **Characters and places** — add a person, place, or prop, or read an uploaded picture. Write that card's prompt, then make its picture.
4. **Shot image** — add a shot, write its prompt, make the picture. **Shot video** turns that shot into a clip.
5. **Voice**, **Music**, then **Final film**.
6. An upload belongs to the step you are on. Tick it to use it as a reference. A reAPI image or video job copies that file to a public URL and sends it. Local engines do not. Other cloud providers stay text only until `S3_PUBLIC_BASE_URL` is a host they can download.

What each code change added: [docs/11-updates.md](docs/11-updates.md).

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

| Mode | LLM | Image | Video | Voice | Music |
|------|-----|-------|-------|-------|-------|
| **local** | LM Studio (`:1234`) | vLLM-Omni Qwen-Image (`:8091`) | MiniMax H3 (ComfyUI `:8188`) | Qwen3-TTS (`:8091`) | off (`none`) |
| **cloud** | OpenRouter | reAPI (GPT Image 2.5 Flare) | reAPI (Seedance 2.0 Fast) | reAPI (Speech 2.8 Turbo) | reAPI (`suno-music`) |
| **hybrid** (default) | OpenRouter (cheap LLM) | vLLM-Omni Qwen-Image | MiniMax H3 (local video) | Qwen3-TTS | off until you pin `reapi` |

**Why hybrid:** token APIs are cheap, clip and music APIs are not. Hybrid keeps chat in the cloud and renders pixels locally. Music stays off until you pin `reapi`. Use `cloud` when you want reAPI stills, clips, voice, and music and will pay for them. See [docs/02-modes-and-slots.md](docs/02-modes-and-slots.md).

### How a run picks engines

1. Each project stores its `mode` plus optional per-slot provider/model pins. New projects use the mode selected in the UI (or `DEFAULT_MODE` when the API is called without one).
2. For a slot with no project pin, env overrides beat the mode default: `LLM_PROFILE`, `IMAGE_PROVIDER`, `VIDEO_PROVIDER`, `TTS_PROFILE`, `MUSIC_PROFILE`. Empty = mode default.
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
| Storage | `STORAGE_BACKEND=local\|s3` · `S3_ENDPOINT_URL` `S3_BUCKET` `S3_ACCESS_KEY` `S3_SECRET_KEY` `S3_PUBLIC_BASE_URL` |
| Product | `MOCK_PROVIDERS` `DEFAULT_MODE` `MAX_PIPELINE_ITERATIONS` |

Postgres versioning: [docs/10-database.md](docs/10-database.md). Queue worker: [docs/09-continuous-workflow.md](docs/09-continuous-workflow.md).

RustFS in compose is on **9100** (S3 API) / **9101** (console) so it does not collide with another service on 9000. Credentials are `anime` / `anime12345`, matching `S3_ACCESS_KEY` / `S3_SECRET_KEY`. `STORAGE_BACKEND=local` does not need RustFS.

### Cloud reference pictures

reAPI will not download `127.0.0.1`, and it rejects `data:` URLs (`20003`). Its fetcher also often cannot resolve a `*.trycloudflare.com` quick-tunnel name (`80007`).

A reAPI image or video job reads the ticked file from RustFS and uploads it to catbox. The request then sends `https://files.catbox.moe/…`. No tunnel is required for that path. The copy is public while catbox keeps it. A file over 8MB is skipped. If the upload fails, the job falls back to `S3_PUBLIC_BASE_URL` and says so.

Local image and video engines never use this URL. Voice and music do not need it.

Other cloud providers still fetch the URL you publish. Leave `S3_PUBLIC_BASE_URL` empty, set `CLOUDFLARED_TUNNEL=true`, restart uvicorn, then from `backend/`:

```bash
python -m app.tunnel
```

That starts `cloudflared tunnel --url $S3_ENDPOINT_URL`, allows anonymous download of `projects/*` only, and prints a `https://….trycloudflare.com/anime-workflow` base. Ctrl+C, or `python -m app.tunnel stop`, closes it. The hostname changes every start. An explicit `S3_PUBLIC_BASE_URL` wins. Anyone with an object URL can download that file while the tunnel is up. Install `cloudflared`, or set `CLOUDFLARED_BIN`. A quick tunnel can be rate-limited (`429`).

---

## Ports

| Port | What |
|------|------|
| 5173 | anime-GenAI-studio UI |
| 8000 | This API (`uvicorn`). Also default **text** vLLM — do not run both on 8000 |
| 5432 | Postgres |
| 6379 | Redis |
| 9100 / 9101 | RustFS S3 + console |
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
| [Code updates](docs/11-updates.md) | What each recent code change added |
| [Workflow](docs/08-workflow.md) | Seven steps, cards, versions, jobs, storage |
| [Continuous workflow](docs/09-continuous-workflow.md) | Redis, BullMQ worker |
| [HTTP API](docs/06-api.md) | `/api/projects`, `/api/media`, `/generate` |
| [Modes and slots](docs/02-modes-and-slots.md) | Engine routing |
| [Local engines](docs/03-local-engines.md) | LM Studio, vLLM, Omni, SGLang, Strata, Comfy |
| [Cloud providers](docs/04-cloud-providers.md) | OpenRouter, reAPI, Google AI Studio, Seedance, GPT Image 2 |
| [MCP](docs/05-mcp.md) | OpenCode tools |
| [Troubleshooting](docs/07-troubleshooting.md) | Keys, ports, empty DB, RustFS 9000 clash |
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
docker-compose.yml            Postgres + Redis + RustFS (9100/9101)
```

---

## Roadmap

- **Now**: seven named steps; per-card prompts; versioned pictures; read an upload; delete uploads and projects; API trace; cloud music via reAPI Suno, Mureka, and Seed Audio
- **Next**: a public object-store URL so cloud image-to-image and image-to-video can send references; a local music model
- **Later**: card lock, auth, Docker app image

---

**Author**: Johnson (Chong Kit Sang) · [johnsonhk88](https://github.com/johnsonhk88) · Started July 2026
