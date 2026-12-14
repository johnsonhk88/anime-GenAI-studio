"""Read an uploaded picture with the chat model. Bytes stay local; the object store is not a public URL."""

from __future__ import annotations

import base64
import re

from app.core.trace import trace_provider
from app.services.mode_factory import is_mock
from app.services.storage.keys import guess_content_type
from app.services.storage.store import get_store
from app.workflow.director import drop_template_names, parse_actions

MAX_VISION_BYTES = 8 * 1024 * 1024
READ_STEPS = {"story", "world", "shot_image"}

_DEFAULT_PROMPT = (
    "Name the people, the place, and any props you can see. "
    "Describe the story background. Write a live-action picture prompt for each."
)


def read_picture(
    asset,
    prompt: str,
    *,
    mode: str,
    profile: str | None,
    model: str | None,
    brief: str = "",
) -> tuple[str, list[dict]]:
    key = asset.storage_key or asset.path
    data = get_store().get(key)
    if not data:
        raise ValueError("That picture is empty.")
    if len(data) > MAX_VISION_BYTES:
        raise ValueError("Picture is too large to read (max 8MB).")
    content_type = asset.content_type or guess_content_type(asset.original_name or key)
    if not str(content_type).startswith("image/"):
        raise ValueError("Read this picture needs an image file.")
    asked = (prompt or "").strip() or _DEFAULT_PROMPT
    if is_mock():
        trace_provider(profile=profile or "mock", model=model or "-", references="bytes")
        return (
            "Picture received. Name the people and the place in the prompt if you want cards created.",
            [],
        )
    return _llm_read(
        data,
        content_type,
        asked,
        mode=mode,
        profile=profile,
        model=model,
        brief=brief,
    )


def _llm_read(
    data: bytes,
    content_type: str,
    prompt: str,
    *,
    mode: str,
    profile: str | None,
    model: str | None,
    brief: str,
) -> tuple[str, list[dict]]:
    from app.services.llm.client import get_llm_client

    schema = (
        'Return JSON {"reply":"...","actions":[...]} only. '
        "Describe what the picture shows. Create or update people, places, and props you can see "
        "or that the user names. Never invent Hero, Shadow Spirit, Key prop, or Opening location "
        "unless the user used those words. Fill prompt with a live-action picture prompt for each card. "
        "set_brief only when the user asked for story background and the story is empty, or when they asked to replace it. "
        "Do not enqueue jobs. "
        "Action types: set_brief, upsert_character, upsert_scene, upsert_object, upsert_panel, note."
    )
    encoded = base64.b64encode(data).decode("ascii")
    client = get_llm_client(mode, profile=profile, model=model)
    trace_provider(profile=profile or "", model=model or client.model, references="bytes")
    raw = client.chat(
        [
            {"role": "system", "content": schema},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{encoded}"}},
                ],
            },
        ]
    )
    actions, reply = parse_actions(raw)
    actions = drop_template_names(actions, prompt)
    actions = [action for action in actions if action.get("type") != "enqueue_job"]
    ask_story = bool(re.search(r"\b(story|background|brief|plot)\b", prompt.lower()))
    if brief and not ask_story:
        actions = [action for action in actions if action.get("type") != "set_brief"]
    if not reply:
        reply = raw.strip() or "Picture read. No cards were changed."
    return reply, actions
