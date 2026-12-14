# Cloud providers

**Service layer.** Hybrid/cloud workflow jobs use these when `MOCK_PROVIDERS=false`. Product: [08-workflow.md](08-workflow.md).

Cloud slots also use HTTP. LLM chat is OpenAI-compatible. Image, video, and TTS on cloud mode go through reAPI, which is async: submit a task, then poll `GET /v1/tasks/{id}`.

## reAPI (default cloud image, video, and TTS)

One Bearer key and one credit balance. `$1 = 1,000 credits`. Failed media tasks are refunded. A retried POST is a new charge — reAPI does not dedupe `Idempotency-Key`.

```env
DEFAULT_MODE=cloud
REAPI_API_KEY=sk-...
# REAPI_KEY=sk-...          # used only when REAPI_API_KEY is unset
REAPI_BASE_URL=https://api.reapi.ai/v1
IMAGE_MODEL=gpt-image-2.5-flare
VIDEO_MODEL=doubao-seedance-2.0-fast-face
TTS_MODEL=speech-2.8-turbo
```

| Slot | Endpoint | Default wire id |
|------|----------|-----------------|
| image | `POST /v1/images/generations` | `gpt-image-2.5-flare` |
| video | `POST /v1/videos/generations` | `doubao-seedance-2.0-fast-face` |
| TTS | `POST /v1/audio/generations` | `speech-2.8-turbo` |
| music | `POST /v1/audio/generations` | `suno-music` |

Page slugs are not wire ids. `gpt-image-2.5` is not a model id; Flare is `gpt-image-2.5-flare`. Seedance Fast is `doubao-seedance-2.0-fast-face`, not `seedance-2.0-fast`. Swap ids with `IMAGE_MODEL` / `VIDEO_MODEL` / `TTS_MODEL`. The client shapes the body by family:

- `gpt-image-*` — `size` (`1024x1024` or custom `WxH`), optional `REAPI_IMAGE_QUALITY`, references in `image_urls`
- `nano-banana-*` — `aspect_ratio` + `resolution` (`REAPI_IMAGE_RESOLUTION`, default `1k`)
- `flux-*` — `aspect_ratio` + `resolution` (`1K`/`2K`), references in `input_urls`
- `*seedream*` — `size`, references in `image`
- Seedance — `resolution` lowercase, `duration` clamped to 4–30, aspect ratio in `size`, `generate_audio`
- Wan — `resolution` uppercase (`480P`), `duration` 2–30, `content_filter: true`. Omitting resolution at the API bills 1080P, so the client always sends one.
- `speech-2.8-*` — `voice_setting.voice_id`. Speaker names use `REAPI_TTS_VOICE`, or `REAPI_TTS_VOICE_MAP` as JSON. A value that already looks like `English_Trustworthy_Man` is sent as-is. `ref_audio` is not a clone on this model.
- Music models on the same audio endpoint: `suno-music` (Suno V6 score, two takes), `suno-sounds` (short looping bed), `mureka-v9-song` (lyrics plus style), `seed-audio-1-5-text-to-audio` (needs one quoted spoken line; the client adds a short cue if the prompt has none). Stem splitters, vocal removers, and ASR are not the Generate button.

Reference images must be public HTTP(S) URLs. reAPI rejects `data:` URLs (`20003`). A `*.trycloudflare.com` host often does not resolve on their fetcher (`80007`).

reAPI image and video jobs do not use the tunnel for this. They read the ticked file from RustFS, upload it to catbox, and send `https://files.catbox.moe/…`. A file over 8MB is skipped. If that upload fails, the job falls back to `S3_PUBLIC_BASE_URL` and says so. Local image and video engines do not use a public URL.

Other cloud providers still need a host they can download:

```bash
# backend/.env: CLOUDFLARED_TUNNEL=true, S3_PUBLIC_BASE_URL empty
python -m app.tunnel
```

The command tunnels `S3_ENDPOINT_URL` (RustFS on `9100`) and allows anonymous `GET` of `projects/*`. Those jobs then send `https://….trycloudflare.com/<bucket>/projects/…`. Ctrl+C closes it. A set `S3_PUBLIC_BASE_URL` wins over the tunnel. Do not expect reAPI to fetch that hostname.

Outputs are downloaded into the project store. CDN links expire. Polling is synchronous inside the job (image timeout 300s, video 900s, audio 300s, every `REAPI_POLL_INTERVAL` seconds). With BullMQ, `QUEUE_ATTEMPTS` resubmits a failed job and can charge again — use `QUEUE_BACKEND=inline` or `QUEUE_ATTEMPTS=1`.

Smoke notebook: `backend/notebooks/reapi-model-test.ipynb`. Docs: https://reapi.ai/docs

## OpenRouter (default cloud LLM + opt-in Seedance backend)

```env
LLM_PROFILE=openrouter
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=deepseek/deepseek-v4.1-flash
```

`deepseek/deepseek-v4.1-flash` is the default cloud LLM. Anthropic and OpenAI models can return `403 This model is not available in your region` depending on where the request leaves from; switch `LLM_MODEL` to a model that serves your region instead of proxying around the restriction.

Hybrid **video** does not use this key. Cloud video defaults to reAPI. Seedance via OpenRouter is opt-in (`VIDEO_PROVIDER=seedance_2.5`, `SEEDANCE_BACKEND=openrouter`).

## Google AI Studio (opt-in cloud image and video)

Hong Kong OpenRouter accounts are blocked from image/video models. Cloud mode uses the Gemini Developer API (`google-genai`), the path verified in `backend/notebooks/google-ai-studio-gemini-test.ipynb`. Hybrid stills and clips stay local.

```env
IMAGE_PROVIDER=nano_banana_2
IMAGE_MODEL=gemini-3.1-flash-lite-image
VIDEO_PROVIDER=gemini_omni
VIDEO_MODEL=gemini-omni-flash-preview
GEMINI_API_KEY=...
# GOOGLE_API_KEY=...   # used only when GEMINI_API_KEY is unset
```

`GEMINI_API_KEY` wins if both are set. An exported variable overrides `.env`. `AQ.` keys need `google-genai>=3.7.0`.

Image calls `models.generate_content` with an image response modality. Video calls `interactions.create` (Gemini Omni, not Veo). Both are text-in only: reference-image edits stay on GPT Image 2, and image-to-video stays on Seedance.

`VIDEO_PROVIDER=veo` is still listed and not implemented. Use `gemini_omni`.

## Seedance 2.5 (opt-in cloud video)

Hybrid video is **local** MiniMax H3 — clip APIs are the expensive part. Seedance is not the cloud default. Set `VIDEO_PROVIDER=seedance_2.5` when you want it.

### OpenRouter backend (default Seedance transport)

```env
VIDEO_PROVIDER=seedance_2.5
SEEDANCE_BACKEND=openrouter
SEEDANCE_MODEL=bytedance/seedance-2.5
OPENROUTER_API_KEY=sk-or-...
```

The client posts chat/completions with `modalities` including video (and audio when enabled).

### Direct backend

```env
SEEDANCE_BACKEND=direct
SEEDANCE_BASE_URL=https://your-seedance-host
SEEDANCE_API_KEY=...
SEEDANCE_MODEL=seedance-2.5
```

`SEEDANCE_BASE_URL` and `SEEDANCE_API_KEY` are required. The client `POST`s `{base}/v1/videos` and polls until complete. Point `SEEDANCE_BASE_URL` at whatever official Ark / aggregator host you use.

Seedance can emit **native scene audio**. Use TTS only when you need a controlled narrator or cloned character voice (`TTS_PROFILE=none` to skip).

## GPT Image 2 (opt-in cloud image)

```env
IMAGE_PROVIDER=gpt_image_2
OPENAI_API_KEY=...
IMAGE_MODEL=gpt-image-2
```

Use this when a reference image must drive identity. The Google image path is text-to-image.

## Other cloud LLMs

```env
LLM_PROFILE=grok
XAI_API_KEY=...

LLM_PROFILE=opencode_go
OPENCODE_API_KEY=...
OPENCODE_GO_BASE_URL=https://opencode.ai/zen/v1

LLM_PROFILE=github_copilot
GITHUB_TOKEN=...
```

Copilot is token-based for now (device OAuth is a later wave).

## Cloud TTS

```env
TTS_PROFILE=openai_speech
OPENAI_API_KEY=...
```

Or disable: `TTS_PROFILE=none`.

## Hybrid live `.env` sketch

Cheap OpenRouter LLM + local Omni stills + local MiniMax H3 video (no Seedance bill):

```env
DEFAULT_MODE=hybrid
MOCK_PROVIDERS=false
OPENROUTER_API_KEY=sk-or-...
LLM_MODEL=your-cheap-openrouter-id
# IMAGE_PROVIDER=vllm_omni   (default)
# VIDEO_PROVIDER=minimax_h3  (default)
```

Need online stills or clips on a hybrid project:

```env
IMAGE_PROVIDER=reapi
VIDEO_PROVIDER=reapi
TTS_PROFILE=reapi
REAPI_API_KEY=...
```

OpenRouter Seedance instead:

```env
VIDEO_PROVIDER=seedance_2.5
SEEDANCE_BACKEND=openrouter
```

Reference-image stills (costs extra, OpenAI):

```env
IMAGE_PROVIDER=gpt_image_2
OPENAI_API_KEY=...
```

## Fully cloud `.env` sketch

```env
DEFAULT_MODE=cloud
MOCK_PROVIDERS=false
OPENROUTER_API_KEY=...          # LLM
REAPI_API_KEY=...               # image + video + TTS
```

Google stills/clips instead of reAPI:

```env
IMAGE_PROVIDER=nano_banana_2
VIDEO_PROVIDER=gemini_omni
GEMINI_API_KEY=...
```

## Outputs

Live adapters write under `backend/data/outputs/` (`references/`, `clips/`, `audio/`). Gitignored.
