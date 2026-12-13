from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.modes import ExecutionMode
from app.core.profiles import IMAGE_PROFILES, LLM_PROFILES, MUSIC_PROFILES, TTS_PROFILES, VIDEO_PROFILES
from app.db.models import Asset, Character, Conversation, Job, MediaVersion, Message, Panel, Project, Prop, Scene, Storyboard
from app.db.session import get_db
from app.queue.dispatch import QueueUnavailable, dispatch_jobs
from app.services.artifacts import put_bytes
from app.services.storage.keys import guess_content_type
from app.services.storage.store import get_store, media_url
from app.workflow.actions import apply_actions
from app.workflow.director import plan_actions
from app.workflow.engine import project_engine
from app.workflow.render import STEPS, merge_render
from app.workflow.serialize import job_payload, object_uri, project_payload
from app.workflow.vision import READ_STEPS, read_picture

MAX_UPLOAD_BYTES = 100 * 1024 * 1024

router = APIRouter(prefix="/api")


class ProjectCreate(BaseModel):
    title: str = "Untitled short"
    mode: str = ""
    brief: str = ""
    llm_profile: str | None = None
    llm_model: str | None = None
    image_provider: str | None = None
    image_model: str | None = None
    video_provider: str | None = None
    video_model: str | None = None
    tts_profile: str | None = None
    tts_model: str | None = None
    music_profile: str | None = None
    music_model: str | None = None


class ProjectPatch(BaseModel):
    title: str | None = None
    mode: str | None = None
    render: dict | None = None
    llm_profile: str | None = None
    llm_model: str | None = None
    image_provider: str | None = None
    image_model: str | None = None
    video_provider: str | None = None
    video_model: str | None = None
    tts_profile: str | None = None
    tts_model: str | None = None
    music_profile: str | None = None
    music_model: str | None = None


class ChatIn(BaseModel):
    content: str
    step: str = "story"


class PanelPatch(BaseModel):
    duration: float | None = None
    prompt: str | None = None
    caption: str | None = None


class PanelIn(BaseModel):
    caption: str = ""
    prompt: str = ""
    duration: float = 5


class CardIn(BaseModel):
    kind: str
    name: str


class CardPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    prompt: str | None = None


class ReadIn(BaseModel):
    prompt: str = ""
    step: str = "story"


class JobIn(BaseModel):
    type: str
    target_id: str = ""


CARD_ATTR = {"character": "characters", "scene": "scenes", "object": "objects"}
CARD_MODEL = {"character": Character, "scene": Scene, "object": Prop}
MEDIA_FIELD = {
    ("character", "image"): "image_path",
    ("scene", "image"): "image_path",
    ("object", "image"): "image_path",
    ("panel", "still"): "still_path",
    ("panel", "clip"): "clip_path",
}

SLOT_FIELDS = {
    "llm": ("llm_profile", "llm_model", LLM_PROFILES),
    "image": ("image_provider", "image_model", IMAGE_PROFILES),
    "video": ("video_provider", "video_model", VIDEO_PROFILES),
    "tts": ("tts_profile", "tts_model", TTS_PROFILES),
    "music": ("music_profile", "music_model", MUSIC_PROFILES),
}
ENGINE_FIELDS = tuple(field for pair in SLOT_FIELDS.values() for field in pair[:2])
MODES = {mode.value for mode in ExecutionMode}


def _ensure_versions(db: Session, project: Project) -> None:
    """Give an existing picture a version row so the user can select it."""
    from app.workflow.versions import remember

    for row in project.characters:
        remember(db, project, "character", row.id, "image", row.image_path)
    for row in project.scenes:
        remember(db, project, "scene", row.id, "image", row.image_path)
    for row in project.objects:
        remember(db, project, "object", row.id, "image", row.image_path)
    for board in project.storyboards:
        for panel in board.panels:
            remember(db, project, "panel", panel.id, "still", panel.still_path)
            remember(db, project, "panel", panel.id, "clip", panel.clip_path)


def _get_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    _ensure_versions(db, project)
    return project


def _conversation(db: Session, project: Project) -> Conversation:
    if project.conversations:
        return project.conversations[0]
    conv = Conversation(project_id=project.id)
    db.add(conv)
    db.flush()
    return conv


def _cards(project: Project, kind: str):
    attr = CARD_ATTR.get(kind)
    if not attr:
        raise HTTPException(422, "card must be a person, place, or prop")
    return getattr(project, attr)


def _card(project: Project, kind: str, card_id: str):
    row = next((item for item in _cards(project, kind) if item.id == card_id), None)
    if row is None:
        raise HTTPException(404, "card not found")
    return row


def _panel(project: Project, panel_id: str) -> Panel:
    panel = next((item for board in project.storyboards for item in board.panels if item.id == panel_id), None)
    if panel is None:
        raise HTTPException(404, "shot not found")
    return panel


def _storyboard(project: Project) -> Storyboard:
    if project.storyboards:
        return project.storyboards[0]
    board = Storyboard(project_id=project.id)
    project.storyboards.append(board)
    return board


def _check_duration(duration: float) -> float:
    if duration < 4 or duration > 15:
        raise HTTPException(422, "duration must be 4-15 seconds")
    return float(duration)


def _drop_token(project: Project, token: str) -> None:
    render = dict(project.render or {})
    refs = render.get("references")
    if not isinstance(refs, dict):
        return
    cleaned = {}
    changed = False
    for step, tokens in refs.items():
        if not isinstance(tokens, list):
            cleaned[step] = tokens
            continue
        kept = [item for item in tokens if item != token]
        cleaned[step] = kept
        if kept != tokens:
            changed = True
    if changed:
        render["references"] = cleaned
        project.render = render


def _delete_key(key: str) -> None:
    if not key or str(key).startswith(("http://", "https://", "/")):
        return
    try:
        get_store().delete(key)
    except Exception:
        return


def _purge_project(project: Project) -> None:
    store = get_store()
    deleter = getattr(store, "delete_prefix", None)
    if callable(deleter):
        try:
            deleter(f"projects/{project.id}")
            return
        except Exception:
            pass
    keys = [asset.storage_key or asset.path for asset in project.assets]
    keys.extend(row.image_path for row in list(project.characters) + list(project.scenes) + list(project.objects))
    keys.extend(version.path for version in project.media_versions)
    for board in project.storyboards:
        for panel in board.panels:
            keys.extend([panel.still_path, panel.clip_path])
    for line in project.vo_lines:
        keys.extend(take.audio_path for take in line.takes)
    keys.extend(cue.audio_path for cue in project.music_cues)
    for key in keys:
        _delete_key(key)


def _apply_slots(project: Project, body, provided: set[str]) -> None:
    for kind, (profile_field, model_field, catalog) in SLOT_FIELDS.items():
        if profile_field in provided:
            profile_id = (getattr(body, profile_field) or "").strip()
            if profile_id:
                profile = catalog.get(profile_id)
                if profile is None:
                    raise HTTPException(422, f"unknown {kind} profile '{profile_id}'")
                if profile_id == "veo":
                    raise HTTPException(422, "video profile 'veo' is not implemented")
                setattr(project, profile_field, profile_id)
                if model_field not in provided:
                    setattr(project, model_field, profile.default_model)
            else:
                setattr(project, profile_field, "")
                if model_field not in provided:
                    setattr(project, model_field, "")
        if model_field in provided:
            setattr(project, model_field, (getattr(body, model_field) or "").strip())


@router.post("/projects")
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    mode = (body.mode or "").strip().lower() or get_settings().default_mode
    if mode not in MODES:
        raise HTTPException(422, f"unknown mode '{body.mode}'")
    project = Project(title=body.title, mode=mode, brief=body.brief)
    db.add(project)
    db.flush()
    db.add(Conversation(project_id=project.id))
    provided = body.model_fields_set & set(ENGINE_FIELDS)
    if provided:
        _apply_slots(project, body, provided)
    db.flush()
    return project_payload(project)


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)):
    rows = db.query(Project).order_by(Project.created_at.desc()).all()
    return [{"id": p.id, "title": p.title, "status": p.status, "mode": p.mode} for p in rows]


@router.get("/projects/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    return project_payload(_get_project(db, project_id))


@router.patch("/projects/{project_id}")
def patch_project(project_id: str, body: ProjectPatch, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    provided = body.model_fields_set

    if "render" in provided:
        try:
            project.render = merge_render(project.render, body.render or {})
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    if "title" in provided:
        title = (body.title or "").strip()
        if not title:
            raise HTTPException(422, "title is required")
        project.title = title[:200]

    if "mode" in provided:
        mode = (body.mode or "").strip().lower()
        if mode not in MODES:
            raise HTTPException(422, f"unknown mode '{body.mode}'")
        project.mode = mode
        for field in ENGINE_FIELDS:
            setattr(project, field, "")

    _apply_slots(project, body, provided)

    db.flush()
    return project_payload(project)


async def _dispatch(db: Session, jobs: list[Job]) -> None:
    try:
        await dispatch_jobs(db, jobs)
    except QueueUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/projects/{project_id}/messages")
async def post_message(project_id: str, body: ChatIn, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    conv = _conversation(db, project)
    step = (body.step or "story").strip()
    if step not in STEPS:
        raise HTTPException(422, f"unknown step '{body.step}'")
    user_msg = Message(conversation_id=conv.id, role="user", content=body.content, step=step)
    db.add(user_msg)
    db.flush()
    empty = not project.characters and not project.scenes and not project.brief
    if empty and step != "story":
        note = "Write the story on the Story step first."
        assistant = Message(conversation_id=conv.id, role="assistant", content=note, step=step)
        db.add(assistant)
        db.flush()
        return {"message": {"role": "assistant", "content": note, "actions": [], "step": step}, "project": project_payload(project)}
    engine = project_engine(project)
    actions = plan_actions(
        body.content,
        is_empty_project=empty,
        mode=engine.mode,
        llm_profile=engine.llm.profile,
        llm_model=engine.llm.model,
    )
    jobs = apply_actions(db, project, actions)
    notes = [a.get("text") for a in actions if a.get("type") == "note" and a.get("text")]
    queued = get_settings().queue_backend == "bullmq" and jobs
    if notes:
        summary = " ".join(notes)
        if jobs:
            summary += f" {'Queued' if queued else 'Ran'} {len(jobs)} job(s)."
    else:
        summary = (
            f"Applied {len(actions)} action(s), queued {len(jobs)} job(s)."
            if queued
            else f"Applied {len(actions)} action(s), ran {len(jobs)} job(s)."
        )
    assistant = Message(
        conversation_id=conv.id,
        role="assistant",
        content=summary,
        actions=actions,
        step=step,
    )
    db.add(assistant)
    db.flush()
    await _dispatch(db, jobs)
    return {
        "message": {"role": "assistant", "content": summary, "actions": actions, "step": step},
        "project": project_payload(project),
    }


@router.patch("/projects/{project_id}/panels/{panel_id}")
def patch_panel(project_id: str, panel_id: str, body: PanelPatch, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    panel = _panel(project, panel_id)
    if body.duration is None and body.prompt is None and body.caption is None:
        raise HTTPException(422, "nothing to update")
    if body.duration is not None:
        panel.duration = _check_duration(body.duration)
    if body.prompt is not None:
        panel.prompt = body.prompt
    if body.caption is not None:
        caption = body.caption.strip()
        if not caption:
            raise HTTPException(422, "caption is required")
        panel.caption = caption
    db.flush()
    return project_payload(project)


@router.post("/projects/{project_id}/jobs")
async def enqueue_job(project_id: str, body: JobIn, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    job = Job(project_id=project.id, type=body.type, target_id=body.target_id, status="queued")
    db.add(job)
    db.flush()
    await _dispatch(db, [job])
    return {"job": job_payload(job), "project": project_payload(project)}


@router.get("/projects/{project_id}/jobs/{job_id}")
def get_job(project_id: str, job_id: str, db: Session = Depends(get_db)):
    _get_project(db, project_id)
    job = db.get(Job, job_id)
    if job is None or job.project_id != project_id:
        raise HTTPException(404, "job not found")
    return {"job": job_payload(job)}


@router.post("/projects/{project_id}/assets")
async def upload_asset(
    project_id: str,
    kind: str = "source_still",
    step: str = "",
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if get_settings().storage_backend != "s3":
        raise HTTPException(400, "Uploads require object storage. Set STORAGE_BACKEND=s3.")
    step = (step or "").strip()
    if step not in STEPS:
        raise HTTPException(422, "Uploads belong to a step. Pass step=story|world|shot_image|shot_video|voice|music|final.")
    project = _get_project(db, project_id)
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file too large (max 100MB)")
    if not data:
        raise HTTPException(400, "empty file")
    filename = file.filename or f"{kind}.bin"
    content_type = file.content_type or guess_content_type(filename)
    stored = put_bytes(
        data,
        project_id=project.id,
        kind=f"{step}_upload",
        filename=filename,
        content_type=content_type,
    )
    asset = Asset(
        project_id=project.id,
        kind=kind,
        path=stored.key,
        storage_key=stored.key,
        content_type=stored.content_type,
        size_bytes=stored.size,
        original_name=filename,
        step=step,
    )
    db.add(asset)
    db.flush()
    return {
        "asset": {
            "id": asset.id,
            "kind": asset.kind,
            "path": asset.path,
            "storage_key": asset.storage_key,
            "content_type": asset.content_type,
            "size_bytes": asset.size_bytes,
            "original_name": asset.original_name,
            "step": asset.step,
            "object_uri": object_uri(asset.storage_key),
            "url": media_url(asset.storage_key),
        },
        "project": project_payload(project),
    }


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    _purge_project(project)
    db.delete(project)
    db.flush()
    return {"deleted": project_id}


@router.delete("/projects/{project_id}/assets/{asset_id}")
def delete_asset(project_id: str, asset_id: str, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    asset = next((item for item in project.assets if item.id == asset_id), None)
    if asset is None:
        raise HTTPException(404, "upload not found")
    _delete_key(asset.storage_key or asset.path)
    _drop_token(project, f"asset:{asset.id}")
    project.assets.remove(asset)
    db.delete(asset)
    db.flush()
    return {"project": project_payload(project)}


@router.post("/projects/{project_id}/assets/{asset_id}/read")
def read_asset(project_id: str, asset_id: str, body: ReadIn, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    step = (body.step or "story").strip()
    if step not in READ_STEPS:
        raise HTTPException(422, "Read this picture on Story, Characters and places, or Shot image.")
    asset = next((item for item in project.assets if item.id == asset_id), None)
    if asset is None:
        raise HTTPException(404, "upload not found")
    engine = project_engine(project)
    try:
        reply, actions = read_picture(
            asset,
            body.prompt,
            mode=engine.mode,
            profile=engine.llm.profile,
            model=engine.llm.model,
            brief=project.brief,
        )
    except FileNotFoundError as exc:
        raise HTTPException(404, "picture file is missing") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        message = str(exc).replace("\n", " ")[:400]
        raise HTTPException(502, f"The chat model could not read this picture. {message}") from exc
    conv = _conversation(db, project)
    asked = body.prompt.strip() or "Read this picture."
    db.add(
        Message(
            conversation_id=conv.id,
            role="user",
            content=f"{asset.original_name or 'picture'}: {asked}",
            step=step,
        )
    )
    apply_actions(db, project, actions)
    db.add(
        Message(
            conversation_id=conv.id,
            role="assistant",
            content=reply,
            actions=actions,
            step=step,
        )
    )
    db.flush()
    return {
        "message": {"role": "assistant", "content": reply, "actions": actions, "step": step},
        "project": project_payload(project),
    }


@router.post("/projects/{project_id}/cards")
def create_card(project_id: str, body: CardIn, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    kind = (body.kind or "").strip()
    model = CARD_MODEL.get(kind)
    if model is None:
        raise HTTPException(422, "card must be a person, place, or prop")
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "name is required")
    row = next((item for item in _cards(project, kind) if item.name.strip().lower() == name.lower()), None)
    if row is None:
        row = model(project_id=project.id, name=name[:120])
        _cards(project, kind).append(row)
        db.flush()
    return {"id": row.id, "kind": kind, "project": project_payload(project)}


@router.patch("/projects/{project_id}/cards/{kind}/{card_id}")
def patch_card(project_id: str, kind: str, card_id: str, body: CardPatch, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    row = _card(project, kind, card_id)
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(422, "name is required")
        row.name = name[:120]
    if body.description is not None:
        row.description = body.description
    if body.prompt is not None:
        row.prompt = body.prompt
    db.flush()
    return project_payload(project)


@router.delete("/projects/{project_id}/cards/{kind}/{card_id}")
def delete_card(project_id: str, kind: str, card_id: str, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    row = _card(project, kind, card_id)
    _drop_token(project, f"{kind}:{row.id}")
    _delete_key(row.image_path)
    for version in list(project.media_versions):
        if version.owner_type == kind and version.owner_id == row.id:
            _delete_key(version.path)
            project.media_versions.remove(version)
            db.delete(version)
    _cards(project, kind).remove(row)
    db.delete(row)
    db.flush()
    return project_payload(project)


@router.post("/projects/{project_id}/panels")
def create_panel(project_id: str, body: PanelIn, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    board = _storyboard(project)
    db.flush()
    order = max((panel.order for panel in board.panels), default=0) + 1
    caption = body.caption.strip() or f"Shot {order}"
    panel = Panel(
        storyboard_id=board.id,
        order=order,
        caption=caption,
        prompt=body.prompt or "",
        duration=_check_duration(body.duration),
    )
    board.panels.append(panel)
    db.flush()
    return project_payload(project)


@router.post("/projects/{project_id}/versions/{version_id}/select")
def select_version(project_id: str, version_id: str, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    version = db.get(MediaVersion, version_id)
    if version is None or version.project_id != project.id:
        raise HTTPException(404, "version not found")
    field = MEDIA_FIELD.get((version.owner_type, version.kind))
    if not field:
        raise HTTPException(422, "version cannot be selected")
    if version.owner_type == "panel":
        row = _panel(project, version.owner_id)
    else:
        row = _card(project, version.owner_type, version.owner_id)
    setattr(row, field, version.path)
    db.flush()
    return project_payload(project)
