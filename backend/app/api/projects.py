from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.modes import ExecutionMode
from app.core.profiles import IMAGE_PROFILES, LLM_PROFILES, TTS_PROFILES, VIDEO_PROFILES
from app.db.models import Asset, Conversation, Job, Message, Project
from app.db.session import get_db
from app.queue.dispatch import QueueUnavailable, dispatch_jobs
from app.services.artifacts import put_bytes
from app.services.storage.keys import guess_content_type
from app.services.storage.store import media_url
from app.workflow.actions import apply_actions
from app.workflow.director import plan_actions
from app.workflow.engine import project_engine
from app.workflow.render import STEPS, merge_render
from app.workflow.serialize import job_payload, object_uri, project_payload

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


class ChatIn(BaseModel):
    content: str
    step: str = "story"


class PanelPatch(BaseModel):
    duration: float | None = None


class JobIn(BaseModel):
    type: str
    target_id: str = ""


SLOT_FIELDS = {
    "llm": ("llm_profile", "llm_model", LLM_PROFILES),
    "image": ("image_provider", "image_model", IMAGE_PROFILES),
    "video": ("video_provider", "video_model", VIDEO_PROFILES),
    "tts": ("tts_profile", "tts_model", TTS_PROFILES),
}
ENGINE_FIELDS = tuple(field for pair in SLOT_FIELDS.values() for field in pair[:2])
MODES = {mode.value for mode in ExecutionMode}


def _get_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def _conversation(db: Session, project: Project) -> Conversation:
    if project.conversations:
        return project.conversations[0]
    conv = Conversation(project_id=project.id)
    db.add(conv)
    db.flush()
    return conv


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
    summary = (
        f"Applied {len(actions)} action(s), queued {len(jobs)} job(s)."
        if queued
        else f"Applied {len(actions)} action(s), ran {len(jobs)} job(s)."
    )
    if notes:
        summary += " " + " ".join(notes)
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
    panel = next((item for board in project.storyboards for item in board.panels if item.id == panel_id), None)
    if panel is None:
        raise HTTPException(404, "shot not found")
    if body.duration is None:
        raise HTTPException(422, "duration is required")
    if body.duration < 4 or body.duration > 15:
        raise HTTPException(422, "duration must be 4-15 seconds")
    panel.duration = float(body.duration)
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
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if get_settings().storage_backend != "s3":
        raise HTTPException(400, "Uploads require object storage. Set STORAGE_BACKEND=s3.")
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
        kind=kind,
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
            "object_uri": object_uri(asset.storage_key),
            "url": media_url(asset.storage_key),
        },
        "project": project_payload(project),
    }
