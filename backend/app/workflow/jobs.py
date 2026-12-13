from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import Job, MusicCue, Panel, Project, VoTake
from app.services.mode_factory import is_mock
from app.services.music.client import generate_bgm
from app.services.storage.store import media_url
from app.workflow.engine import project_engine
from app.workflow.serialize import project_payload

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
            result = _regen_stills(project.scenes, "scene", project, job.target_id)
        elif job.type == "regen_object_still":
            result = _regen_stills(project.objects, "object", project, job.target_id)
        elif job.type == "regen_character_still":
            result = _regen_stills(project.characters, "character", project, job.target_id)
        elif job.type == "regen_panel_still":
            result = _regen_panel_still(project, job.target_id)
        elif job.type == "regen_panel_clip":
            result = _regen_panel_clip(project, job.target_id)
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
        result = synthesize_voiceover(
            line.text,
            voice=line.speaker,
            mode=engine.mode,
            project_id=project.id,
            provider=engine.tts.profile,
            model=engine.tts.model,
        )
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
    result = generate_bgm(cue.mood_prompt or project.brief, duration=cue.duration or 30, project_id=project.id)
    cue.audio_path = result.audio_path
    payload = result.to_dict()
    payload["audio_url"] = media_url(cue.audio_path)
    return payload


def _regen_stills(rows, kind: str, project: Project, target_id: str = "") -> dict:
    from app.agents.tools.reference import generate_reference_image

    outputs = []
    engine = project_engine(project)
    for row in _filter(rows, target_id):
        prompt = row.prompt or row.name
        result = generate_reference_image(
            prompt,
            mode=engine.mode,
            project_id=project.id,
            provider=engine.image.profile,
            model=engine.image.model,
        )
        row.image_path = result.get("image_path") or ""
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


def _regen_panel_still(project: Project, target_id: str = "") -> dict:
    from app.agents.tools.reference import generate_reference_image

    outputs = []
    engine = project_engine(project)
    for panel in _panels(project, target_id):
        prompt = panel.prompt or panel.caption or f"shot {panel.order}"
        result = generate_reference_image(
            prompt,
            mode=engine.mode,
            project_id=project.id,
            provider=engine.image.profile,
            model=engine.image.model,
        )
        panel.still_path = result.get("image_path") or ""
        outputs.append(
            {
                "id": panel.id,
                "still_path": panel.still_path,
                "still_url": media_url(panel.still_path),
                **_media_meta(result),
            }
        )
    return {"stills": outputs}


def _regen_panel_clip(project: Project, target_id: str = "") -> dict:
    from app.agents.tools.reference import generate_reference_image
    from app.agents.tools.video_generation import generate_video_clip

    outputs = []
    engine = project_engine(project)
    for panel in _panels(project, target_id):
        prompt = panel.prompt or panel.caption or f"shot {panel.order}"
        if not panel.still_path:
            still = generate_reference_image(
                prompt,
                mode=engine.mode,
                project_id=project.id,
                provider=engine.image.profile,
                model=engine.image.model,
            )
            panel.still_path = still.get("image_path") or ""
        if is_mock():
            panel.clip_path = panel.still_path
            clip = {
                "clip_path": panel.clip_path,
                "provider": "mock",
                "duration": panel.duration,
            }
        else:
            refs = [panel.still_path] if panel.still_path else []
            clip = generate_video_clip(
                {"description": prompt, "duration_seconds": panel.duration or 4.5},
                reference_images=refs,
                character_designs=[{"name": n} for n in (panel.character_names or [])],
                mode=engine.mode,
                project_id=project.id,
                provider=engine.video.profile,
                model=engine.video.model,
            )
            panel.clip_path = clip.get("clip_path") or panel.clip_path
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
