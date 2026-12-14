from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.trace import trace_result
from app.db.models import Job, MusicCue, Panel, Project, VoTake
from app.services.mode_factory import is_mock
from app.services.music.client import generate_bgm
from app.services.storage.store import media_url
from app.workflow.engine import project_engine
from app.workflow.render import project_render
from app.workflow.serialize import project_payload
from app.workflow.versions import remember

KNOWN_JOBS = {
    "regen_vo_audio",
    "regen_bgm",
    "regen_scene_still",
    "regen_object_still",
    "regen_character_still",
    "regen_panel_still",
    "regen_panel_clip",
    "mix",
}

_META_KEYS = (
    "provider",
    "model",
    "task_id",
    "credits",
    "error",
    "fallback",
    "ignored_image_urls",
    "note",
    "duration_sent",
)


def _media_meta(payload: dict | None) -> dict:
    """Keep provider diagnostics when a job result is stored."""
    if not isinstance(payload, dict):
        return {}
    return {key: payload[key] for key in _META_KEYS if payload.get(key) not in (None, "", [], {})}


def _fallback_errors(value) -> list[str]:
    """Find placeholder fallbacks so a job cannot look successful when it is not."""
    errors: list[str] = []
    if isinstance(value, dict):
        if value.get("fallback"):
            errors.append(str(value.get("error") or f"{value.get('provider', 'provider')} fallback"))
        for child in value.values():
            errors.extend(_fallback_errors(child))
    elif isinstance(value, list):
        for child in value:
            errors.extend(_fallback_errors(child))
    return list(dict.fromkeys(errors))


def run_job(db: Session, job: Job) -> Job:
    project = db.get(Project, job.project_id)
    if project is None:
        job.status = "failed"
        job.error = "project missing"
        return job
    job.status = "running"
    db.flush()
    try:
        if job.type == "regen_vo_audio":
            result = _regen_vo(project)
        elif job.type == "regen_bgm":
            result = _regen_bgm(project)
        elif job.type == "regen_scene_still":
            result = _regen_stills(db, project.scenes, "scene", project, job.target_id)
        elif job.type == "regen_object_still":
            result = _regen_stills(db, project.objects, "object", project, job.target_id)
        elif job.type == "regen_character_still":
            result = _regen_stills(db, project.characters, "character", project, job.target_id)
        elif job.type == "regen_panel_still":
            result = _regen_panel_still(db, project, job.target_id)
        elif job.type == "regen_panel_clip":
            result = _regen_panel_clip(db, project, job.target_id)
        elif job.type == "mix":
            result = _mix(project)
        else:
            raise RuntimeError(f"unknown job type {job.type}")

        job.result = result
        errors = _fallback_errors(result)
        if errors:
            job.status = "failed"
            job.error = "; ".join(errors)
        else:
            job.status = "done"
            if job.type == "mix":
                project.status = "ready"
            elif project.status == "draft":
                project.status = "developing"
    except Exception as extra:
        job.status = "failed"
        job.error = str(extra)
    return job


def run_jobs(db: Session, jobs: list[Job]) -> None:
    for job in jobs:
        run_job(db, job)


def _filter(rows, target_id: str):
    if not target_id:
        return list(rows)
    matched = [row for row in rows if row.id == target_id]
    if not matched:
        raise RuntimeError(f"target {target_id} not found")
    return matched


_KIND_LABEL = {"character": "person", "scene": "place", "object": "prop", "panel": "shot"}


def _ready_rows(rows, kind: str) -> tuple[list, str]:
    label = _KIND_LABEL.get(kind, kind)
    if not rows:
        raise RuntimeError(f"No {label} yet.")
    ready = []
    missing = []
    for row in rows:
        name = getattr(row, "name", None) or f"shot {getattr(row, 'order', '')}"
        if (getattr(row, "prompt", None) or "").strip():
            ready.append(row)
        else:
            missing.append(str(name).strip())
    if not ready:
        raise RuntimeError(f"Write a prompt for {', '.join(missing)} first.")
    note = f"Skipped {', '.join(missing)} because the prompt is empty." if missing else ""
    return ready, note


def _commit_media(db: Session, project: Project, row, owner_type: str, kind: str, field: str, result: dict, path_key: str) -> str:
    """Keep the previous file. A failed provider call does not become the current picture."""
    trace_result(result)
    failed = bool(result.get("fallback"))
    new_path = "" if failed else (result.get(path_key) or "")
    current = getattr(row, field) or ""
    if not new_path:
        return current
    if current and current != new_path:
        remember(db, project, owner_type, row.id, kind, current)
    remember(db, project, owner_type, row.id, kind, new_path)
    setattr(row, field, new_path)
    return new_path


_TEXT_ONLY = {"nano_banana_2": "image", "gemini_omni": "video", "veo": "video"}
_REF_BYTE_CAP = 8_000_000


def _reference_keys(project: Project, step: str) -> list[str]:
    tokens = (project_render(project).get("references") or {}).get(step) or []
    keys = []
    panels = []
    if project.storyboards:
        panels = list(project.storyboards[0].panels)
    lookup = {
        "asset": {row.id: row.storage_key or row.path for row in project.assets},
        "character": {row.id: row.image_path for row in project.characters},
        "scene": {row.id: row.image_path for row in project.scenes},
        "object": {row.id: row.image_path for row in project.objects},
        "panel": {row.id: row.still_path for row in panels},
    }
    for token in tokens:
        kind, _, ident = str(token).partition(":")
        key = (lookup.get(kind) or {}).get(ident) or ""
        if key and key not in keys:
            keys.append(key)
    return keys


def _reapi_public_refs(keys: list[str]) -> tuple[list[str], str]:
    """Publish stored pictures to a public https URL. reAPI rejects data URLs."""
    from pathlib import Path

    from app.services.reapi.params import host_reference
    from app.services.storage.keys import guess_content_type
    from app.services.storage.store import get_store, public_url

    store = get_store()
    sent: list[str] = []
    notes: list[str] = []
    for key in keys:
        text = str(key or "").strip()
        if not text:
            continue
        if text.startswith("data:"):
            notes.append("reAPI rejected an inline picture. A public https URL is required.")
            continue
        if text.startswith(("http://", "https://")):
            sent.append(text)
            continue
        try:
            data = store.get(text)
        except Exception:
            notes.append("A reference picture could not be read from storage, so it was not sent.")
            continue
        if len(data) > _REF_BYTE_CAP:
            notes.append("A reference picture is over 8MB, so it was not sent.")
            continue
        ctype = guess_content_type(text, "image/jpeg")
        if not ctype.startswith("image/"):
            ctype = "image/jpeg"
        try:
            sent.append(host_reference(data, Path(text).name, ctype))
        except Exception:
            public = public_url(text)
            if public:
                sent.append(public)
                notes.append("The public file host failed. The tunnel URL was sent, and reAPI may not resolve it.")
            else:
                notes.append("The reference picture could not be published to a public URL.")
    return sent, " ".join(dict.fromkeys(notes))


def _usable_refs(keys: list[str], provider: str) -> tuple[list[str], str]:
    from app.services.storage.store import public_url

    if provider in _TEXT_ONLY:
        if keys:
            return [], f"{provider} is text-only. Reference pictures were not sent."
        return [], ""
    if provider == "reapi":
        return _reapi_public_refs(keys)
    sent = []
    skipped = []
    for key in keys:
        public = public_url(key)
        if public:
            sent.append(public)
        else:
            skipped.append(key)
    note = ""
    if skipped:
        note = (
            "Reference pictures were not sent because this install has no public URL "
            "(set S3_PUBLIC_BASE_URL, or CLOUDFLARED_TUNNEL=true and run python -m app.tunnel). "
            "Text only was used."
        )
    return sent, note


def _still(prompt: str, project: Project, *, step: str = "shot_image") -> dict:
    engine = project_engine(project)
    render = project_render(project)
    from app.agents.tools.reference import generate_reference_image

    sent, note = _usable_refs(_reference_keys(project, step), engine.image.profile)
    result = generate_reference_image(
        prompt,
        mode=engine.mode,
        project_id=project.id,
        provider=engine.image.profile,
        model=engine.image.model,
        size=render["image_size"],
        quality=render["image_quality"] or None,
        image_urls=sent,
    )
    if note:
        result = {**result, "note": note, "reference_count": len(sent)}
    elif sent:
        result = {**result, "reference_count": len(sent)}
    return result


def _panels(project: Project, target_id: str = "") -> list[Panel]:
    if not project.storyboards:
        return []
    return _filter(project.storyboards[0].panels, target_id)


def _regen_vo(project: Project) -> dict:
    from app.agents.tools.assembly import synthesize_voiceover

    takes = []
    engine = project_engine(project)
    for line in project.vo_lines:
        if not line.text.strip():
            continue
        render = project_render(project)
        result = synthesize_voiceover(
            line.text,
            voice=render["voice_id"] or line.speaker,
            mode=engine.mode,
            project_id=project.id,
            provider=engine.tts.profile,
            model=engine.tts.model,
            response_format=render["voice_format"] or "wav",
            instructions=render["voice_emotion"],
            speed=float(render["voice_speed"] or 1),
        )
        trace_result(result)
        take = VoTake(
            vo_line_id=line.id,
            audio_path=result.get("audio_path") or "",
            provider=result.get("provider") or engine.tts.profile,
            voice=line.speaker,
        )
        line.takes.append(take)
        takes.append(
            {
                "line_id": line.id,
                "audio_path": take.audio_path,
                "audio_url": media_url(take.audio_path),
                **_media_meta(result),
            }
        )
    return {"takes": takes, "mock": is_mock()}


def _regen_bgm(project: Project) -> dict:
    cue = project.music_cues[0] if project.music_cues else None
    if cue is None:
        cue = MusicCue(project_id=project.id, name="Score bed", mood_prompt=project.brief or "cinematic")
        project.music_cues.append(cue)
    render = project_render(project)
    try:
        duration = float(render["music_duration"] or cue.duration or 30)
    except (TypeError, ValueError):
        duration = cue.duration or 30
    cue.duration = duration
    prompt = (render.get("music_prompt") or cue.mood_prompt or project.brief or "").strip()
    if prompt:
        cue.mood_prompt = prompt
    engine = project_engine(project)
    result = generate_bgm(
        prompt,
        duration=duration,
        project_id=project.id,
        profile=engine.music.profile,
        model=engine.music.model,
        title=cue.name or "Score",
        instrumental=str(render.get("music_instrumental") or "true") != "false",
        version=render.get("music_version") or "V6",
    )
    cue.audio_path = result.audio_path
    payload = result.to_dict()
    trace_result(payload)
    payload["audio_url"] = media_url(cue.audio_path)
    return payload


def _regen_stills(db: Session, rows, kind: str, project: Project, target_id: str = "") -> dict:
    chosen, skipped = _ready_rows(_filter(rows, target_id), kind)
    outputs = [{"note": skipped}] if skipped else []
    for row in chosen:
        result = _still(row.prompt, project, step="world")
        _commit_media(db, project, row, kind, "image", "image_path", result, "image_path")
        outputs.append(
            {
                "id": row.id,
                "kind": kind,
                "image_path": row.image_path,
                "image_url": media_url(row.image_path),
                **_media_meta(result),
            }
        )
    return {"stills": outputs}


def _regen_panel_still(db: Session, project: Project, target_id: str = "") -> dict:
    panels, skipped = _ready_rows(_panels(project, target_id), "panel")
    outputs = [{"note": skipped}] if skipped else []
    for panel in panels:
        result = _still(panel.prompt, project)
        _commit_media(db, project, panel, "panel", "still", "still_path", result, "image_path")
        outputs.append(
            {
                "id": panel.id,
                "still_path": panel.still_path,
                "still_url": media_url(panel.still_path),
                **_media_meta(result),
            }
        )
    return {"stills": outputs}


def _regen_panel_clip(db: Session, project: Project, target_id: str = "") -> dict:
    from app.agents.tools.video_generation import generate_video_clip

    panels, skipped = _ready_rows(_panels(project, target_id), "panel")
    outputs = [{"note": skipped}] if skipped else []
    engine = project_engine(project)
    for panel in panels:
        prompt = panel.prompt
        if is_mock():
            clip = {
                "clip_path": panel.still_path,
                "provider": "mock",
                "duration": panel.duration,
            }
            _commit_media(db, project, panel, "panel", "clip", "clip_path", clip, "clip_path")
        else:
            render = project_render(project)
            sent, note = _usable_refs(_reference_keys(project, "shot_video"), engine.video.profile)
            clip = generate_video_clip(
                {
                    "description": prompt,
                    "duration_seconds": panel.duration or 4.5,
                    "resolution": render["video_resolution"],
                    "aspect_ratio": render["video_aspect"],
                },
                reference_images=sent,
                character_designs=[{"name": n} for n in (panel.character_names or [])],
                mode=engine.mode,
                project_id=project.id,
                provider=engine.video.profile,
                model=engine.video.model,
            )
            if sent:
                clip["reference_count"] = len(sent)
            if note:
                clip["note"] = note
            _commit_media(db, project, panel, "panel", "clip", "clip_path", clip, "clip_path")
        outputs.append(
            {
                "id": panel.id,
                "still_path": panel.still_path,
                "still_url": media_url(panel.still_path),
                "clip_path": panel.clip_path,
                "clip_url": media_url(panel.clip_path),
                **_media_meta(clip),
            }
        )
    return {"clips": outputs, "mock": is_mock()}


def _mix(project: Project) -> dict:
    vo_paths = []
    for line in project.vo_lines:
        if line.takes:
            vo_paths.append(line.takes[-1].audio_path)
    bgm = project.music_cues[0].audio_path if project.music_cues else ""
    clips = []
    if project.storyboards:
        clips = [p.clip_path for p in sorted(project.storyboards[0].panels, key=lambda x: x.order) if p.clip_path]
    final_key = ""
    note = "Mix stub: concat clips, lay VO, duck BGM. Real mux when clip files exist."
    try:
        final_key = _try_mux(project, clips, vo_paths, bgm)
        if final_key:
            note = "Muxed picture + VO + ducked BGM."
    except Exception as extra:
        note = f"Mix plan only ({extra})"
    plan = {
        "clips": clips,
        "clip_urls": [media_url(c) for c in clips],
        "vo": vo_paths,
        "vo_urls": [media_url(v) for v in vo_paths],
        "bgm": bgm,
        "bgm_url": media_url(bgm),
        "duck_bgm_under_vo": True,
        "final_path": final_key or (clips[0] if clips else ""),
        "final_url": media_url(final_key or (clips[0] if clips else "")),
        "note": note,
    }
    return {"mix": plan, "snapshot": {"vo_count": len(vo_paths), "has_bgm": bool(bgm), "clip_count": len(clips)}}


def _try_mux(project: Project, clips: list[str], vo_paths: list[str], bgm: str) -> str:
    from tempfile import NamedTemporaryFile

    from app.services.artifacts import put_bytes
    from app.services.storage.store import get_store

    store = get_store()
    local_clips = [store.local_path(key) for key in clips]
    if not local_clips or any(path is None for path in local_clips):
        return ""
    if not all(str(path).endswith(".mp4") for path in local_clips):
        return ""
    try:
        from moviepy import AudioFileClip, CompositeAudioClip, VideoFileClip, concatenate_videoclips
    except ImportError:
        return ""

    videos = [VideoFileClip(str(path)) for path in local_clips]
    picture = concatenate_videoclips(videos, method="compose")
    tracks = []
    if picture.audio is not None:
        tracks.append(picture.audio.with_volume_scaled(0.35))
    for key in vo_paths:
        path = store.local_path(key)
        if path:
            tracks.append(AudioFileClip(str(path)))
    bgm_path = store.local_path(bgm) if bgm else None
    if bgm_path:
        tracks.append(AudioFileClip(str(bgm_path)).with_volume_scaled(0.25))
    tmp = NamedTemporaryFile(suffix=".mp4", delete=False)
    tmp.close()
    out = picture.with_audio(CompositeAudioClip(tracks)) if tracks else picture
    out.write_videofile(tmp.name, logger=None)
    picture.close()
    data = open(tmp.name, "rb").read()
    stored = put_bytes(data, project_id=project.id, kind="mix", filename="mix.mp4", content_type="video/mp4")
    return stored.key


def snapshot(project: Project) -> dict:
    return project_payload(project)
