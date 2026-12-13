"""Request and provider traces. Never include storage keys or credentials."""

from __future__ import annotations

import logging
import sys

log = logging.getLogger("app.trace")


def configure_trace() -> None:
    log.setLevel(logging.INFO)
    if not any(isinstance(handler, logging.StreamHandler) for handler in log.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
    log.propagate = False


def safe_path(path: str) -> str:
    """Hide object keys that are embedded in media URLs."""
    if (path or "").startswith("/api/media/"):
        return "/api/media/…"
    return path or ""


def api_message(method: str, path: str, status: int, elapsed_ms: float) -> str:
    return f"api {method} {safe_path(path)} {status} {elapsed_ms:.0f}ms"


def provider_message(
    *,
    profile: str,
    model: str,
    task_id: str,
    credits,
    references: str,
) -> str:
    credit = "-" if credits in (None, "", []) else credits
    return (
        f"provider profile={profile or '-'} model={model or '-'} "
        f"task_id={task_id or '-'} credits={credit} references={references or 'none'}"
    )


def trace_api(method: str, path: str, status: int, elapsed_ms: float) -> None:
    log.info("%s", api_message(method, path, status, elapsed_ms))


def trace_provider(*, profile: str, model: str, task_id: str = "", credits=None, references: str = "none") -> None:
    log.info(
        "%s",
        provider_message(
            profile=profile,
            model=model,
            task_id=task_id,
            credits=credits,
            references=references,
        ),
    )


def reference_state(result: dict | None) -> str:
    if not isinstance(result, dict):
        return "none"
    if result.get("reference_count"):
        return "sent"
    note = str(result.get("note") or "").lower()
    if "not sent" in note or "text only" in note or "text-only" in note:
        return "skipped"
    if result.get("ignored_image_urls"):
        return "skipped"
    return "none"


def trace_result(result: dict | None) -> None:
    if not isinstance(result, dict):
        return
    trace_provider(
        profile=str(result.get("provider") or "-"),
        model=str(result.get("model") or "-"),
        task_id=str(result.get("task_id") or ""),
        credits=result.get("credits"),
        references=reference_state(result),
    )
