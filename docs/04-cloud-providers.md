# Cloud providers

**Service layer.** Hybrid/cloud workflow jobs use these when `MOCK_PROVIDERS=false`. Product: [08-workflow.md](08-workflow.md).

Cloud slots also use HTTP. LLM chat is OpenAI-compatible. Image and video APIs differ per vendor.

## OpenRouter (default cloud LLM + opt-in Seedance backend)

```env
LLM_PROFILE=openrouter
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=anthropic/claude-sonnet-4.6
```

Hybrid **video** does not use this key. Cloud video defaults to Google AI Studio. Seedance via OpenRouter is opt-in (`VIDEO_PROVIDER=seedance_2.5`, `SEEDANCE_BACKEND=openrouter`).

## Google AI Studio (default **cloud** image and video)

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
IMAGE_PROVIDER=nano_banana_2
VIDEO_PROVIDER=gemini_omni
GEMINI_API_KEY=...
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
GEMINI_API_KEY=...              # image + video
OPENAI_API_KEY=...              # TTS (openai_speech); or TTS_PROFILE=none
```

## Outputs

Live adapters write under `backend/data/outputs/` (`references/`, `clips/`, `audio/`). Gitignored.
