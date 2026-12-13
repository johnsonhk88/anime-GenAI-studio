# Modes and slots

**Service layer.** anime-GenAI-studio ([08-workflow.md](08-workflow.md)) picks a project `mode`; these slots decide which engines jobs call.

A **mode** is only a bundle of defaults. Each run has five slots: `llm`, `image`, `video`, `tts`, `music`. Any slot can be overridden without changing mode.

```
GET /health/slots
```

## Defaults

| Mode | LLM | Image | Video | TTS | Music |
|------|-----|-------|-------|-----|-------|
| `local` | `lmstudio` | `vllm_omni` | `minimax_h3` | `qwen3_tts` | `none` |
| `cloud` | `openrouter` | `reapi` | `reapi` | `reapi` | `reapi` (`suno-music`) |
| `hybrid` | `openrouter` | `vllm_omni` | `minimax_h3` | `qwen3_tts` | `none` |

Unknown mode strings fall back to **hybrid**.

**Why hybrid is cheap LLM + local video:** token APIs (OpenRouter, etc.) are relatively inexpensive. Clip APIs (reAPI Seedance, Gemini Omni) are not. Hybrid keeps story/chat/prompts in the cloud and burns GPU locally for H3/LTX (or Omni stills). Use `cloud` when you want reAPI stills, clips, and voice-over and will pay for them.

## Per-project selection

The studio inspector can change the mode and pin a provider/model for each slot. That writes `PATCH /api/projects/{id}`.

Resolution order per slot:

1. Project pin (`llm_profile`/`llm_model`, `image_provider`/`image_model`, `video_provider`/`video_model`, `tts_profile`/`tts_model`, `music_profile`/`music_model`).
2. Environment override.
3. Mode default.

Changing the mode clears the pins, so the new bundle applies. A pinned provider without a model uses that provider's default model, not another provider's `*_MODEL`. `GET /api/engines` lists profiles; `GET /api/engines/{kind}/{profile}/models` returns live model ids where the provider exposes them, curated ids for reAPI, or the default.

## Overrides

Set these in `backend/.env` (see [`.env.example`](../backend/.env.example)). Empty means “use the mode default”. They apply only to projects that have not pinned that slot.

| Env | Slot | Examples |
|-----|------|----------|
| `LLM_PROFILE` | llm | `lmstudio`, `vllm`, `vllm_omni`, `sglang`, `strata`, `ollama`, `openrouter`, `grok`, `opencode_go`, `github_copilot` |
| `LLM_MODEL` | llm model id | whatever `/v1/models` returns |
| `LLM_BASE_URL` | llm URL override | `http://gpu-host:8000/v1` |
| `IMAGE_PROVIDER` | image | `vllm_omni`, `sglang_diffusion`, `comfyui`, `reapi`, `nano_banana_2`, `gpt_image_2` |
| `IMAGE_MODEL` | image model | `qwen-image`, `gpt-image-2.5-flare`, `gemini-3.1-flash-lite-image` |
| `VIDEO_PROVIDER` | video | `reapi`, `gemini_omni`, `seedance_2.5`, `minimax_h3`, `ltx_2.5`, `veo` |
| `TTS_PROFILE` | tts | `qwen3_tts`, `cosyvoice3`, `comfy_tts`, `reapi`, `openai_speech`, `none` |
| `TTS_ENABLED` | tts on/off | `false` forces tts slot `none` |
| `MUSIC_PROFILE` | music | `reapi`, `none` |
| `MUSIC_MODEL` | music model | `suno-music`, `suno-sounds`, `mureka-v9-song`, `seed-audio-1-5-text-to-audio` |
| `SEEDANCE_BACKEND` | Seedance transport | `openrouter` or `direct` |
| `MOCK_PROVIDERS` | skip real HTTP | `true` / `false` |

Deprecated alias: `AGENT_MODEL=sglang:qwen-small` sets `LLM_PROFILE=sglang` and `LLM_MODEL=qwen-small`.

## What each path is for

| Goal | Mode + notes |
|------|----------------|
| No network, JSON shapes | `MOCK_PROVIDERS=true` (any mode) |
| Privacy, offline | `DEFAULT_MODE=local` |
| Cheap LLM + local clips | `DEFAULT_MODE=hybrid` + `OPENROUTER_API_KEY` + MiniMax H3/LTX |
| Paid cloud image/video/voice/music | `DEFAULT_MODE=cloud` + OpenRouter (LLM) + `REAPI_API_KEY` |
| Skip music | `MUSIC_PROFILE=none` |
| OpenRouter Seedance clips | `VIDEO_PROVIDER=seedance_2.5` (`SEEDANCE_BACKEND=openrouter`) |
| GPT Image 2 character sheets | `IMAGE_PROVIDER=gpt_image_2` (reference edits; cloud default is text-to-image) |
| Skip voice-over | `TTS_PROFILE=none` or `TTS_ENABLED=false` |
| vLLM instead of LM Studio | `LLM_PROFILE=vllm` |

## Keys required when `MOCK_PROVIDERS=false`

Only **active** slots are validated.

- `local` with defaults: no cloud keys (Strata still needs `STRATA_API_KEY` if you select it)
- `hybrid` with defaults: `OPENROUTER_API_KEY` for the LLM only. Video is local `minimax_h3`. Set `IMAGE_PROVIDER=reapi` and `VIDEO_PROVIDER=reapi` only if you opt into paid stills/clips. `VIDEO_PROVIDER=seedance_2.5` opts into OpenRouter Seedance instead. `IMAGE_PROVIDER=nano_banana_2` / `VIDEO_PROVIDER=gemini_omni` opts into Google AI Studio.
- `cloud` with defaults: `OPENROUTER_API_KEY` (LLM) + `REAPI_API_KEY` (image, video, voice, and music). `REAPI_KEY` is accepted when `REAPI_API_KEY` is unset. Set `TTS_PROFILE=none` to drop voice-over. Set `MUSIC_PROFILE=none` to drop the score. Google and OpenAI keys are only required if you override those slots.

Startup prints a boxed error if a required key is missing.
