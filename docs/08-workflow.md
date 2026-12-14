# Workflow product (chat + boards)

This is the **film** layer. Service adapters (LLM / image / video / TTS) sit underneath and are called from jobs.

A **project** holds:

- Chat messages, one thread per step
- People, places, and props, each with its own prompt and picture versions
- Shots, each with a picture version and a video version
- Spoken lines and takes
- Music cues
- Jobs and uploads that belong to one step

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

## Steps

The page names are the function, not film jargon. What each code change added: [11-updates.md](11-updates.md).

1. **New project.** Pick mode, provider, and model in the engine bar. Changing mode clears those pins.
2. **Story.** Write the short. The first message saves the brief. It does not invent Hero, Shadow Spirit, or Key prop, and it does not start picture, voice, or music jobs.
3. **Characters and places.** A person can appear in a shot. A place is a location. A prop is an object. Add one by name, or **Read this picture**. Select a card and write its prompt. **Make character pictures**, **Make place pictures**, and **Make prop pictures** use that card's prompt when it is selected. If none of that kind is selected, each card uses its own prompt. An empty prompt is skipped.
4. **Shot image**, then **Shot video.** Add a shot, write its prompt, make the picture, then the video. Length is 4–15 seconds.
5. **Voice**, **Music**, **Final film.** Music uses the music engine. Cloud `reapi` can call `suno-music`, `suno-sounds`, `mureka-v9-song`, or `seed-audio-1-5-text-to-audio`. The first take is current. `none` fails the job instead of saving silence.
6. Remaking a picture or clip adds a version. Click **Use** to make one current. The current file is what later steps can use as a reference.
7. Uploads belong to the step you are on. Tick several as references. A reAPI image or video job copies each ticked file to `https://files.catbox.moe/…` and sends that. Other cloud providers need `S3_PUBLIC_BASE_URL` or `python -m app.tunnel`, or the job stays text only and says so. Local engines do not need a public URL.
8. **Delete project** removes the rows and the objects under `projects/{id}/`.

Follow-ups that still enqueue from chat: `VO text: …`, `regen VO audio`, `BGM: …`, `mix`. Saying only "scene" or "prop" does not create a template card.

`QUEUE_BACKEND=inline` finishes on the request. `bullmq` needs Redis and `python -m app.worker`.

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
| `regen_bgm` | Music engine. Cloud reapi calls `suno-music`, `suno-sounds`, `mureka-v9-song`, or `seed-audio-1-5-text-to-audio`. Mock writes a silent WAV. `none` fails the job. |
| `regen_scene_still` | One picture per place, or only `target_id`. Uses that card's prompt. Keeps older versions. |
| `regen_object_still` | Same for props |
| `regen_character_still` | Same for people |
| `regen_panel_still` | Shot image for one shot (`target_id`) or every shot that has a prompt |
| `regen_panel_clip` | Shot video. Mock copies the shot image until a video engine writes mp4. |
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

- A local music model. Hybrid and local stay on `none` until you pin `reapi`.
- Non-reAPI cloud image-to-image and image-to-video until `S3_PUBLIC_BASE_URL` or a cloudflared tunnel is up. reAPI publishes its own reference URL. Local engines do not need one.
- A lock checkbox on a card. Prompts are edited on the card, not only in chat.
