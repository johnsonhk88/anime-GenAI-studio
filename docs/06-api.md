# HTTP API

Base: `http://localhost:8000` · Swagger: http://localhost:8000/docs  
Cwd: `backend/` so `.env` loads.

Two surfaces:

- **Workflow** `/api/projects…` — chat, bible, jobs (the product)
- **Legacy coordinator** `POST /generate` — optional Deep Agents one-shot

---

## Workflow

CORS allows `http://localhost:5173`.

### `POST /api/projects`

```json
{ "title": "Untitled short", "mode": "hybrid", "brief": "" }
```

Returns the full project payload (empty boards). The same slot fields as `PATCH` may be included, so a new project can start on a chosen provider and model. `mode` does not clear those fields on create.

### `GET /api/projects`

`[{ "id", "title", "status", "mode" }]`

### `GET /api/projects/{id}`

Bible: `characters`, `scenes`, `objects`, `panels`, `vo_lines` (with `takes`), `music_cues`, `jobs`, `messages`, `assets`.

`engine` is the resolved bundle for this project: `mode` plus `llm`, `image`, `video`, `tts`, each with `profile`, `model`, `source` (`project`/`env`/`mode`), and `model_source`.

Media fields include both storage keys (`image_path`, `clip_path`, `audio_path`) and browser URLs (`image_url`, `clip_url`, `audio_url`, `assets[].url`) served by `/api/media/...`.

People, places, props, and shots include `versions`: `{ id, kind, path, url, current, created_at }`. `kind` is `image`, `still`, or `clip`. `current` is the file later steps can use. Remaking adds a version. It does not delete the previous file.

404 if missing.

### `PATCH /api/projects/{id}`

```json
{ "mode": "cloud", "image_provider": "reapi", "image_model": "gpt-image-2.5-flare" }
```

Accepts `title`, `mode`, `render`, and any of `llm_profile`, `llm_model`, `image_provider`, `image_model`, `video_provider`, `video_model`, `tts_profile`, `tts_model`, `music_profile`, `music_model`.

`render` may set `image_size`, `image_quality`, `video_resolution`, `video_aspect`, `voice_id`, `voice_speed`, `voice_emotion`, `voice_format`, `music_duration`, `music_prompt`, `music_instrumental` (`true` or `false`), `music_version` (`V6`, `V6_MINI`, `V6_WILD`), and `references`. `references` maps a step to tokens such as `asset:{id}` or `panel:{id}`. Unknown values return 422.

Uploads require `STORAGE_BACKEND=s3` and `step` (`story`, `world`, `shot_image`, `shot_video`, `voice`, `music`, or `final`). A file is stored for that step only.

- `title` renames the project. Blank is 422. It does not clear engine pins.

- Unknown mode/provider returns 422. `veo` is rejected as not implemented.
- `mode` clears all pins before any slot fields in the same request are applied.
- A provider without a model writes that provider's default model.
- Returns the updated project payload, including `engine`.

### `GET /api/engines`

Modes, mode defaults, provider profiles, default models, whether the required key is set, and whether a profile is implemented.

### `GET /api/engines/{kind}/{profile}/models`

`kind` is `llm`, `image`, `video`, or `tts`. Optional `q` is a case-insensitive substring.

OpenAI-compatible providers (OpenRouter, local engines, OpenAI) are listed from that provider's `GET /models`, filtered to the slot. reAPI has no `/models` route; its wire ids come from the OpenAPI model enum, filtered to image, video, or voice. If the live catalog fails, the response falls back to a short curated list and sets `error`.

### `POST /api/projects/{id}/messages`

```json
{ "content": "Dark-fantasy 30s short, scarred swordsman vs temple spirit.", "step": "story" }
```

`step` is `story`, `world`, `shot_image`, `shot_video`, `voice`, `music`, or `final`. The user and assistant lines are stored on that step, so each page has its own chat. A message on any step except `story` is refused until the story exists.

Stores the user line, runs the director, applies actions, then **runs or queues jobs** (`QUEUE_BACKEND=inline` vs `bullmq`). Returns `{ message, project }`.

The first Story message saves the brief. It does not invent Hero, Shadow Spirit, or Key prop, and it does not start picture, voice, or music jobs. People, places, and props come from names in the story, from Add person / Add place / Add prop, or from Read this picture.

### `POST /api/projects/{id}/jobs`

```json
{ "type": "regen_vo_audio", "target_id": "" }
```

`type`: `regen_vo_audio` | `regen_bgm` | `regen_scene_still` | `regen_object_still` | `regen_character_still` | `regen_panel_still` | `regen_panel_clip` | `mix`

`target_id` selects one person, place, prop, or shot. Empty means every card of that kind that already has a prompt. A card with an empty prompt is skipped. A failed provider fallback does not replace the current picture.

Returns `{ job, project }`. Inline: `job.status` is `done`/`failed` on this response. BullMQ: `queued` (503 if Redis is down). Poll `GET /api/projects/{id}` or:

### `GET /api/projects/{id}/jobs/{job_id}`

`{ "job": { "id", "type", "status", "error", "result", "target_id" } }` — 404 if missing.

### `DELETE /api/projects/{id}`

Deletes the project rows and the objects under `projects/{id}/`. Returns `{ "deleted": id }`.

### `PATCH /api/projects/{id}/cards/{kind}/{card_id}`

`kind` is `character`, `scene`, or `object`. Body may set `name`, `description`, and `prompt`. Each card has its own prompt.

### `POST /api/projects/{id}/cards`

`{ "kind": "character", "name": "Kyoko" }` creates that card. A matching name returns the existing card.

### `DELETE /api/projects/{id}/cards/{kind}/{card_id}`

Deletes the card and its stored pictures.

### `POST /api/projects/{id}/versions/{version_id}/select`

Makes that generated picture or clip the current one. Older files stay.

### `DELETE /api/projects/{id}/assets/{asset_id}`

Deletes one upload from the object store and the project.

### `POST /api/projects/{id}/assets/{asset_id}/read`

`{ "prompt": "Name the people and the place", "step": "story" }` sends the image bytes to the chat model. `step` is `story`, `world`, or `shot_image`. The reply is stored on that step's chat and may create or update cards. It does not start a picture job.

### `POST /api/projects/{id}/assets?kind=source_still`

Multipart file field `file`. `kind` examples: `source_still`, `source_video`. Stored via `STORAGE_BACKEND` (`local` or `s3`). Max 100MB. Returns `url` (`/api/media/...`).

### `GET /api/media/{key}`

Streams a stored object (Range supported). Keys look like `projects/{id}/{kind}/{file}`.

---

## Health

### `GET /health`

```json
{ "status": "ok", "queue": { "backend": "inline" } }
```

With `QUEUE_BACKEND=bullmq`, `queue` also has `redis` (`ok`/`down`) and job `counts`. Does not probe engines.

### `GET /health/slots`

Default **mode** slots, `mock_providers`, Seedance backend, profile catalog, `pipeline_agent` (whether Deep Agents started).

```bash
curl -s http://localhost:8000/health/slots | python3 -m json.tool
```

---

## `POST /generate` (optional coordinator)

**Blocking** `agent.invoke`. 503 if the coordinator was not created at boot (workflow still works).

```json
{
  "clip_path": "/absolute/path/to/anime.mp4",
  "mode": "hybrid",
  "max_iterations": 3,
  "voiceover_text": ""
}
```

Missing `clip_path` → 422.

The coordinator LLM is the **default** mode’s LLM slot at process start. Restart uvicorn after changing `LLM_PROFILE` / keys / `MOCK_PROVIDERS`.
