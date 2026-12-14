# Code updates

What each recent code change adds. Product walkthrough: [08-workflow.md](08-workflow.md). HTTP: [06-api.md](06-api.md).

Restart the API after pulling these changes. Postgres boot runs Alembic, including `20261213_0005` (`media_versions`). `.env` is not reloaded by `--reload`.

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

## Seven named steps

The studio is no longer one chat plus a filmstrip. The pages are **Story**, **Characters and places**, **Shot image**, **Shot video**, **Voice**, **Music**, and **Final film**. Each page has its own chat, preview, and button. The names describe the function, not film jargon.

- `frontend/src/lib/pipeline.js` — step names, blurbs, and which button belongs on which page.
- `frontend/src/App.jsx`, `StepPanel.jsx`, `StepPreview.jsx` — the seven pages.
- `backend/app/workflow/render.py` — step ids and the settings each page may save.
- `backend/alembic/versions/20261213_0003_steps_and_render.py` — chat lines remember their step; projects store `render`.

## Per-step settings

Image size and quality, video length, resolution, and shape, voice id, speed, emotion, and file type, and music length are saved on the project. The button on that page uses those values. A shot video length is 4–15 seconds and is stored on the shot.

- `backend/app/workflow/render.py` — allowed values. Unknown values return 422.
- `frontend/src/components/studio/StepPanel.jsx` — the controls.
- `PATCH /api/projects/{id}` with `render`, and `PATCH /api/projects/{id}/panels/{panel_id}` for shot length and shot prompt.

## Engine picker

A project can pin mode, provider, and model. Resolution order is project pin, then env override, then mode default. Changing mode clears the pins. Provider model lists are searchable. Cloud chat defaults to `deepseek/deepseek-v4.1-flash` because some Claude and GPT models return 403 from Hong Kong.

- `backend/app/api/engines.py` — catalog and model search.
- `backend/app/workflow/engine.py` — pin, env, then mode.
- `frontend/src/components/studio/EngineBar.jsx` — the picker.
- `backend/alembic/versions/20261213_0002_project_engine.py` — pin columns.

## Uploads belong to a step

An upload is stored in the object store for one step. It can be opened, ticked as a reference, and deleted. Delete removes the object and the row. Uploads require `STORAGE_BACKEND=s3`.

- `backend/alembic/versions/20261213_0004_asset_step.py` — `assets.step`.
- `POST /api/projects/{id}/assets?step=...` and `DELETE /api/projects/{id}/assets/{asset_id}`.
- `frontend/src/components/studio/StepPanel.jsx` — upload, tick, open, delete.

## Reference pictures, or text only

Image and video jobs can send several ticked pictures. reAPI accepts only a public HTTP(S) URL. It rejects `data:` URLs, and its fetcher often cannot resolve a quick-tunnel host. A reAPI job copies the stored file to catbox and sends that URL. It does not pretend image-to-video worked if the copy fails. Local image and video engines do not use a public URL. Other cloud providers still need `S3_PUBLIC_BASE_URL` or a tunnel.

- `backend/app/workflow/jobs.py` — `_reference_keys` and `_usable_refs`.
- `backend/app/services/storage/store.py` — `public_url`. reAPI does not use this for references. See [Cloud reference pictures](#cloud-reference-pictures).
- [04-cloud-providers.md](04-cloud-providers.md) — the public-URL rule.

## A failed provider call is failed

`job.status == done` is not proof of a real cloud file. If the adapter stored a placeholder fallback, the job is `failed` and the error is kept. A failed still does not become the current picture.

- `backend/app/workflow/jobs.py` — `_fallback_errors` and `_commit_media`.

## No Hero / Key prop template

The first Story message saves the story. It does not create Hero, Shadow Spirit, Opening location, or Key prop, and it does not start picture, voice, or music jobs. A person is someone who can appear in a shot. A place is a location. A prop is an object. Name them, or let a picture reading create them. Cards already named Hero can be renamed or deleted.

- `backend/app/workflow/director.py` — story save and name filter. The old bootstrap is gone.

## Each card has its own prompt

Select a person, place, or prop. Its prompt is on that page. **Make character pictures** uses only the selected person's prompt. Place and prop buttons do the same. If none of that kind is selected, each card uses its own prompt. A card with an empty prompt is skipped. Add person, Add place, and Add prop create a named card. They do not invent a placeholder name.

- `POST/PATCH/DELETE /api/projects/{id}/cards/...`
- `frontend/src/components/studio/StepPanel.jsx` — the prompt box and add buttons.

## Remake keeps the previous picture

A new picture or clip is another version. It does not replace the file. Under the card, preview a version and click **Use**. The current choice is what later steps can use as a reference. Shot images and shot videos work the same way.

- `backend/app/workflow/versions.py` — append a version, keep the old file, move the current pointer.
- `backend/alembic/versions/20261213_0005_media_versions.py` — `media_versions`.
- `POST /api/projects/{id}/versions/{version_id}/select`
- `frontend/src/components/studio/StepPreview.jsx` — version strip.

## Delete a project

**Delete project** is in the left rail. One request removes the project rows and the objects under `projects/{id}/`. It does not ask the database twice.

- `DELETE /api/projects/{id}`
- `backend/app/services/storage/local.py` and `s3.py` — `delete_prefix`.
- `frontend/src/components/studio/Rail.jsx`

## Read an uploaded picture

On Story, Characters and places, and Shot image, select an upload, add a prompt, and click **Read this picture**. The image bytes go to the chat model, because the local object store is not a public URL. The reply stays in that step's chat and can fill the story or create and update cards and their prompts. It does not start a paid picture job. If the selected chat model cannot see images, the chat shows that error and does not invent cards.

- `backend/app/workflow/vision.py`
- `POST /api/projects/{id}/assets/{asset_id}/read`

## API and provider trace

Each API call logs method, path, status, and how long it took. A provider call adds profile, model, task id, credits, and whether reference pictures were sent, skipped, or sent as bytes. Storage keys are not logged. Media paths are logged as `/api/media/…`.

- `backend/app/core/trace.py`
- `backend/app/main.py` — request middleware.
- `backend/app/workflow/jobs.py`, `director.py`, `vision.py` — provider lines.

## Music engine

**Generate the music** calls a music engine. It does not save a silent file and call that success. Cloud mode defaults to reAPI. Hybrid and local stay on `none` until you pin `reapi`, so they do not spend credits by accident. Mock mode still writes silence. Restart uvicorn so Alembic adds `music_profile` and `music_model`.

The Music page sends the prompt, length, instrumental switch, and Suno version. All of these post to `POST /v1/audio/generations` and poll `GET /v1/tasks/{id}`.

| Wire id | reAPI card | What the button sends |
|---------|------------|------------------------|
| `suno-music` | Suno V6 | Instrumental score unless vocals are on. `style`, `title`, `duration` 10–60, `version` `V6` / `V6_MINI` / `V6_WILD`. Two takes. The first is current. |
| `suno-sounds` | Suno, cheaper bed | Short looping bed from the prompt. |
| `mureka-v9-song` | Mureka V9 | Style prompt plus lyrics. Instrumental mode sends an `[Instrumental]` lyric block. One song. |
| `seed-audio-1-5-text-to-audio` | Seed Audio 1.5 | Text-to-audio. The API requires one quoted spoken line. If the prompt has none, a short cue is added. |

Stem splitters, vocal removers, voice changers, and ASR are on the reAPI audio page, but they need an existing file. They are not this button. Speech 2.8 stays on the Voice engine.

- `backend/app/services/music/client.py` — request shape per model, then download.
- `backend/app/core/profiles.py` — `MUSIC_PROFILES`.
- `backend/app/core/modes.py` — cloud music is `reapi`; hybrid and local are `none`.
- `backend/alembic/versions/20261214_0006_music_engine.py` — project pins.
- Engine bar **Music** row. `MUSIC_PROFILE` / `MUSIC_MODEL` override the mode default.

## Cloud reference pictures

reAPI image and video jobs need a public `http(s)` URL. Three things do not work:

- RustFS on `127.0.0.1`. Their servers cannot download it.
- `data:image/…;base64,…`. The gateway returns `20003`.
- `https://….trycloudflare.com/…`. The gateway accepts it, then the fetcher often cannot resolve the host (`80007`).

The job reads the ticked file from RustFS and uploads it to catbox. `image_urls` then contains `https://files.catbox.moe/…`. That host answers a plain GET. The copy is public while catbox keeps it. A file over 8MB is skipped. If the upload fails, the job sends `S3_PUBLIC_BASE_URL` and says the tunnel host may not resolve.

Local engines do not call this. Voice and music do not need it.

`python -m app.tunnel` is still there for other cloud providers. It opens a Cloudflare quick tunnel to `S3_ENDPOINT_URL`, allows anonymous `GET` of `projects/*`, and writes the public base. `CLOUDFLARED_TUNNEL=true` with `S3_PUBLIC_BASE_URL` empty makes those jobs read it. A set `S3_PUBLIC_BASE_URL` wins. Ctrl+C or `python -m app.tunnel stop` closes it. Do not use that hostname for reAPI.

- `backend/app/workflow/jobs.py` — `_reapi_public_refs`.
- `backend/app/services/reapi/params.py` — `host_reference`.
- `backend/app/services/storage/tunnel.py` — tunnel for non-reAPI providers.
- `backend/app/tunnel.py` — `python -m app.tunnel`.

## Still not done

- A local music model. Cloud music uses reAPI Suno. Hybrid and local stay on `none` until you pin `reapi`.
- Non-reAPI cloud image-to-image and image-to-video stay text only until `S3_PUBLIC_BASE_URL` is set or `python -m app.tunnel` is running with `CLOUDFLARED_TUNNEL=true`. reAPI publishes its own reference URL.
- There is no lock checkbox on a card yet.
