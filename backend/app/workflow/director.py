from __future__ import annotations

import json
import re

from app.core.trace import trace_provider
from app.services.mode_factory import is_mock

TEMPLATE_NAMES = {
    "hero",
    "shadow spirit",
    "key prop",
    "opening location",
    "revised character",
    "revised scene",
    "revised prop",
}

_STORY_NOTE = (
    "Story saved. People, places, and props are created from names in the story "
    "or from a picture you read. Each card's prompt stays empty until you write it "
    "or read a picture."
)


def parse_actions(raw: str) -> tuple[list[dict], str]:
    start, end = (raw or "").find("{"), (raw or "").rfind("}")
    if start < 0 or end < start:
        return [], ""
    try:
        parsed = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return [], ""
    actions = parsed.get("actions") or []
    if not isinstance(actions, list):
        actions = []
    reply = str(parsed.get("reply") or "").strip()
    return [item for item in actions if isinstance(item, dict)], reply


def drop_template_names(actions: list[dict], source: str) -> list[dict]:
    """Drop invented template cards unless the user actually wrote that name."""
    source_l = (source or "").lower()
    kept = []
    for action in actions or []:
        if not isinstance(action, dict):
            continue
        name = str(action.get("name") or "").strip().lower()
        if name in TEMPLATE_NAMES and name not in source_l:
            continue
        scene = str(action.get("scene") or "").strip().lower()
        if scene in TEMPLATE_NAMES and scene not in source_l:
            action["scene"] = ""
        for key in ("characters", "objects"):
            values = action.get(key)
            if isinstance(values, list):
                action[key] = [
                    item
                    for item in values
                    if str(item).strip().lower() not in TEMPLATE_NAMES or str(item).strip().lower() in source_l
                ]
        kept.append(action)
    return kept


def _save_story(text: str) -> list[dict]:
    return [
        {"type": "set_brief", "brief": text.strip()},
        {"type": "note", "text": _STORY_NOTE},
    ]


def _extract_story(
    text: str,
    *,
    mode: str,
    profile: str | None,
    model: str | None,
) -> list[dict]:
    from app.services.llm.client import get_llm_client

    schema = (
        'Return JSON {"actions":[...],"reply":"..."} only. '
        "Extract only people, places, and props the story actually names. Use those names. "
        "Never invent Hero, Shadow Spirit, Key prop, Opening location, Revised character, "
        "Revised scene, or Revised prop. Set prompt to an empty string. Do not enqueue jobs. "
        "Add upsert_panel only for a shot the story actually describes, and leave its prompt empty. "
        "Action types: set_brief, upsert_character, upsert_scene, upsert_object, upsert_panel, note."
    )
    try:
        client = get_llm_client(mode, profile=profile, model=model)
        trace_provider(profile=profile or "", model=model or client.model, references="none")
        raw = client.chat(
            [
                {"role": "system", "content": schema},
                {"role": "user", "content": text},
            ]
        )
        actions, reply = parse_actions(raw)
        actions = drop_template_names(actions, text)
        actions = [action for action in actions if action.get("type") != "enqueue_job"]
        for action in actions:
            if action.get("type") in {"upsert_character", "upsert_scene", "upsert_object", "upsert_panel"}:
                action.pop("prompt", None)
        if not any(action.get("type") == "set_brief" for action in actions):
            actions.insert(0, {"type": "set_brief", "brief": text.strip()})
        if reply:
            actions.append({"type": "note", "text": reply})
        elif not any(action.get("type") == "note" for action in actions):
            actions.append({"type": "note", "text": _STORY_NOTE})
        return actions
    except Exception:
        return _save_story(text)


def _followup(text: str) -> list[dict]:
    lower = text.lower()
    actions: list[dict] = []
    if re.search(r"\b(bgm|music|score|soundtrack)\b", lower):
        actions.append(
            {
                "type": "upsert_music_cue",
                "name": "Score bed",
                "mood_prompt": text.strip(),
                "duration": 30.0,
            }
        )
        actions.append({"type": "enqueue_job", "job_type": "regen_bgm"})
    if re.search(r"\b(vo audio|voice[- ]?over audio|tts|speak|narrat)\b", lower) and "text" not in lower:
        actions.append({"type": "enqueue_job", "job_type": "regen_vo_audio"})
    if re.search(r"\b(vo text|voice[- ]?over text|dialogue|narration|script|line)\b", lower):
        actions.append(
            {
                "type": "upsert_vo_line",
                "panel_order": 1,
                "speaker": "narrator",
                "text": text.strip(),
                "emotion": "revised",
            }
        )
    if re.search(r"\b(mix|assemble|final|mux)\b", lower):
        actions.append({"type": "enqueue_job", "job_type": "mix"})
    if re.search(r"\b(character|scene|object|prop)\b", lower) and not actions:
        actions.append(
            {
                "type": "note",
                "text": "Name the person, place, or prop, or read a picture. Cards are not created from a template.",
            }
        )
    if not actions:
        actions.append(
            {
                "type": "upsert_vo_line",
                "panel_order": 1,
                "speaker": "narrator",
                "text": text.strip(),
                "emotion": "note",
            }
        )
        actions.append(
            {
                "type": "note",
                "text": "Applied as VO text. Say 'regen VO audio', 'BGM', or 'mix' for jobs.",
            }
        )
    return actions


def plan_actions(
    text: str,
    *,
    is_empty_project: bool,
    mode: str = "hybrid",
    llm_profile: str | None = None,
    llm_model: str | None = None,
) -> list[dict]:
    """Turn a chat message into structured workflow actions."""
    if is_empty_project:
        if is_mock():
            return _save_story(text)
        return _extract_story(text, mode=mode, profile=llm_profile, model=llm_model)
    if is_mock():
        return _followup(text)
    return _llm_actions(text, mode=mode, profile=llm_profile, model=llm_model)


def _llm_actions(
    text: str,
    *,
    mode: str = "hybrid",
    profile: str | None = None,
    model: str | None = None,
) -> list[dict]:
    from app.services.llm.client import get_llm_client

    schema = (
        'Return JSON {"actions": [...], "reply": "..."} only. '
        "Use only names the user wrote. Never invent Hero, Shadow Spirit, Key prop, "
        "Opening location, Revised character, Revised scene, or Revised prop. "
        "Leave prompt empty unless the user wrote a picture prompt. "
        "Action types: set_brief, upsert_character, upsert_scene, upsert_object, upsert_panel, "
        "upsert_vo_line, upsert_music_cue, enqueue_job (job_type: regen_vo_audio|regen_bgm|"
        "regen_scene_still|regen_object_still|regen_character_still|regen_panel_still|"
        "regen_panel_clip|mix), note."
    )
    try:
        client = get_llm_client(mode, profile=profile, model=model)
        trace_provider(profile=profile or "", model=model or client.model, references="none")
        raw = client.chat(
            [
                {"role": "system", "content": schema},
                {"role": "user", "content": text},
            ]
        )
        actions, reply = parse_actions(raw)
        actions = drop_template_names(actions, text)
        if reply and not any(action.get("type") == "note" for action in actions):
            actions.append({"type": "note", "text": reply})
        if actions:
            return actions
    except Exception:
        pass
    return _followup(text)
