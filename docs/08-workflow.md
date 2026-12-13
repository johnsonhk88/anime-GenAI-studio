# Workflow product (chat + boards)

This is the **film** layer. Service adapters (LLM / image / video / TTS) sit underneath and are called from jobs.

A **project** holds:

- Chat messages (brief + “change the prompt / regen this”)
- Storyboard panels
- Characters, **scenes**, **objects**
- **VO text** and **VO audio** takes
- **BGM** cues
- Jobs and optional uploaded assets

Chat and uploads write the same records. Regenerating one VO line must not rebuild the whole film.

Project `mode=hybrid` (default) = cheap OpenRouter LLM + **local** MiniMax H3 video. Cloud image/video/TTS is reAPI (`mode=cloud`). Google AI Studio and OpenRouter Seedance are overrides.

Postgres via `DB_HOST` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_PORT` / `DB_SCHEMA`. `docker compose up -d postgres`. Migrations: [10-database.md](10-database.md).

## Run

Terminal 1 — from `backend/`:

```bash
source .venv/bin/activate
# MOCK_PROVIDERS=true
uvicorn app.main:app --reload --port 8000
```

Terminal 2:

```bash
cd frontend
npm install && npm run dev
```

http://localhost:5173

With `QUEUE_BACKEND=bullmq`, also run `python -m app.worker` and Redis ([09](09-continuous-workflow.md)).

## First-slice behavior

1. New project  
2. Director brief (no file required) → panels, characters, scenes, objects, VO lines, BGM cue  
3. Studio: **Engine** picker (mode + LLM/image/video/voice provider and model), filmstrip, preview, **Generate still/clip**, drop refs on the stage
4. Jobs: VO audio (real WAV, silent when mocked) + BGM (silent WAV). `QUEUE_BACKEND=inline` finishes on the request; `bullmq` needs Redis + `python -m app.worker`  
4. Follow-ups (English keywords): `VO text: …`, `regen VO audio`, `BGM: taiko`, `scene`, `object` / `prop`, `mix`  
5. Mix stub: `{ clips, vo, bgm, duck_bgm_under_vo }` — real mux when clip files exist  

Upload: UI drop zone / asset bin, or `POST /api/projects/{id}/assets?kind=source_still` (or `source_video`). Files live in local `OUTPUT_DIR` or S3 (`STORAGE_BACKEND`). Preview via `GET /api/media/{key}`. Chat stays the director.

Engine pins are per project. A provider fallback is stored in the job result and marks the job `failed`; it does not leave a misleading `done` badge.

## Chat without the UI

```bash
ID=$(curl -s -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{"title":"Temple short","mode":"hybrid"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

curl -s -X POST http://localhost:8000/api/projects/$ID/messages \
  -H "Content-Type: application/json" \
  -d '{"content":"Dark-fantasy 30s short, scarred swordsman vs temple spirit."}' | python3 -m json.tool

curl -s -X POST http://localhost:8000/api/projects/$ID/jobs \
  -H "Content-Type: application/json" \
  -d '{"type":"mix"}'
```

## Job types

| `type` | Effect |
|--------|--------|
| `regen_vo_audio` | TTS each VO line → `vo_takes` |
| `regen_bgm` | Write score WAV (silence placeholder) |
| `regen_scene_still` | Image adapter / mock PNG on each scene |
| `regen_object_still` | Same for props |
| `regen_character_still` | Same for characters |
| `regen_panel_still` | Still for one panel (`target_id`) or all |
| `regen_panel_clip` | Clip (mock uses the still until a video engine writes mp4) |
| `mix` | Plan: clips + VO + ducked BGM; muxes when real `.mp4` clips exist |

Prompt edits are stored on `prompt_versions` when upserts include a new prompt.

## Postgres

```bash
docker compose up -d postgres
```

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=anime_workflow
DB_USER=anime
DB_PASSWORD=anime
DB_SCHEMA=public
```

Then `alembic upgrade head` from `backend/` (also on uvicorn boot). Full walkthrough: [10-database.md](10-database.md).

## Queue (Redis + BullMQ)

```bash
docker compose up -d redis
```

```env
QUEUE_BACKEND=bullmq
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
REDIS_CLUSTER_MODE=false
REDIS_TLS_ENABLE=false
```

Third terminal: `python -m app.worker` from `backend/`. Full loop: [09-continuous-workflow.md](09-continuous-workflow.md).

Pytest keeps `QUEUE_BACKEND=inline` (no Redis).

## Not in this slice

- Real BGM model  
- Real per-panel Seedance / H3 files (job + UI exist; engines still need to be up)  
- Lock checkboxes and inline prompt editors (use chat + regen buttons)
