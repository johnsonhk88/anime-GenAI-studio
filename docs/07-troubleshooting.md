# Troubleshooting

## Missing API key

Boxed `ConfigurationError` for an **active** slot. Workflow chat with `MOCK_PROVIDERS=true` does not need cloud keys.

- Hybrid live → `OPENROUTER_API_KEY` for the **LLM** only; video defaults to local H3
- Cloud image/video/TTS → `REAPI_API_KEY` or `REAPI_KEY`
- Opt-in Google image/video → `GEMINI_API_KEY` or `GOOGLE_API_KEY` (`GEMINI_API_KEY` wins if both are set)
- Opt-in OpenAI TTS → `OPENAI_API_KEY` when `TTS_PROFILE=openai_speech`
- Opt-in Seedance → `VIDEO_PROVIDER=seedance_2.5` plus `OPENROUTER_API_KEY` (or direct Seedance keys)
- Opt-in GPT Image 2 → `IMAGE_PROVIDER=gpt_image_2` plus `OPENAI_API_KEY`
- reAPI `image_urls` must be a public http(s) URL. Data URLs are rejected (`20003`). A `*.trycloudflare.com` host often does not resolve on reAPI's fetcher (`80007`). reAPI jobs upload the stored picture to catbox and send `https://files.catbox.moe/…`. Other cloud providers still use `S3_PUBLIC_BASE_URL` or `python -m app.tunnel`. A file over 8MB is skipped.
- API trace lines are on stderr: `api METHOD /path STATUS ms` and `provider profile= model= task_id= credits= references=`. Keys are not logged. `/api/media/...` is logged as `/api/media/…`.
- BullMQ retries a failed reAPI job as a new charged task. Prefer `QUEUE_BACKEND=inline`, or set `QUEUE_ATTEMPTS=1`.
- Direct Seedance → `SEEDANCE_BASE_URL` + `SEEDANCE_API_KEY`

The API **still starts** if the Deep Agents coordinator fails; `/generate` then returns 503. Use `/api/projects` / the UI.

## UI cannot reach the API

- API on `:8000`, UI `npm run dev` on `:5173`
- Proxy is in `frontend/vite.config.js`
- Browser should call `/api/projects` on 5173, not 8000, unless you set CORS and hit the API directly

## Empty boards after chat

The first Story message only saves the brief. It does not create Hero or Key prop. Add a person, place, or prop, or use Read this picture. Check `GET /api/projects/{id}`.

## Jobs stuck `queued`

Worker is not running, or Redis is down.

```bash
docker compose up -d redis
redis-cli ping
cd backend && source .venv/bin/activate && python -m app.worker
curl -s http://localhost:8000/health | python3 -m json.tool
```

`queue.redis` must be `ok`. POST `/jobs` returning 503 means enqueue failed — start Redis and retry. Pytest uses `QUEUE_BACKEND=inline` and does not need Redis. Daily loop: [09-continuous-workflow.md](09-continuous-workflow.md).

## Postgres empty in DBeaver

The API does **not** use `DATABASE_URL`. Set discrete vars and restart uvicorn:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=anime_workflow
DB_USER=anime
DB_PASSWORD=anime
DB_SCHEMA=public
```

`docker compose up -d postgres`, then open schema `DB_SCHEMA` (default `public`). Uvicorn runs **Alembic** `upgrade head` on Postgres boot. Step-by-step: [10-database.md](10-database.md). Pytest uses a temp SQLite file via `DB_ENGINE=sqlite` (not for `.env`).

## `/health` ok but `/generate` fails

`/health` does not probe engines. `/health/slots` → `pipeline_agent`. Coordinator needs LM Studio (or your LLM profile):

```bash
curl -s http://127.0.0.1:1234/v1/models
curl -s http://127.0.0.1:8091/v1/models
curl -s http://127.0.0.1:8000/v1/models
```

## Wrong port: text vLLM vs Omni

| Port | Profile |
|------|---------|
| 1234 | LM Studio chat |
| 8000 | vLLM **text** |
| 8091 | vLLM-**Omni** (image + TTS) |
| 30000 | SGLang |
| 8080 | Strata |
| 8188 | ComfyUI |
| 5173 | anime-GenAI-studio UI |
| 5432 | Postgres |
| 6379 | Redis (BullMQ) |
| 9100 | RustFS S3 API (host; container 9000) |
| 9101 | RustFS console |

Host **9000/9001** are often taken by another object store (`storage`). This compose maps RustFS to **9100/9101**. Sign in with `anime` / `anime12345`. `STORAGE_BACKEND=local` does not need RustFS.

```bash
docker compose up -d postgres redis          # enough for API + BullMQ
docker compose up -d rustfs                  # only for STORAGE_BACKEND=s3
```

`IMAGE_PROVIDER=vllm_omni` needs `VLLM_OMNI_BASE_URL`, not `VLLM_BASE_URL`.

## `"fallback": "mock"` on a live tool call

Adapter error: engine down, missing Comfy JSON, Seedance 4xx, wrong Omni model name.

## Local Comfy video

No workflow JSON is shipped. See [`backend/workflows/README.md`](../backend/workflows/README.md). Use Seedance or mocks until then.

## `/generate` hangs

Synchronous coordinator. Use `max_iterations: 1` or skip it and stay on workflow chat. Workflow jobs use Redis/BullMQ when `QUEUE_BACKEND=bullmq`.

## Tests

```bash
cd backend && pytest tests/ -v
```

Uses temp SQLite + mocks. Ignore `venv-backend-test`; use `.venv`.

## MCP

cwd `backend/`, venv has `fastmcp`, `/reload` in OpenCode. Smoke: `list_slots`.

## Notebooks mention Gemini / Veo

`reapi-model-test.ipynb` is the cloud image/video/TTS reference. `google-ai-studio-gemini-test.ipynb` is the opt-in Google path (Gemini image + Gemini Omni). `03_test_gemini.ipynb` is an older probe. Veo is not implemented — use `reapi` or `gemini_omni`. Routing is still `/health/slots`.
