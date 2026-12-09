"""Async reAPI task client.

Image, video, and audio generation return a task id. Poll GET /tasks/{id}
until completed or failed. Do not retry a submit: reAPI charges each POST.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from app.services.http import join_url
from app.services.reapi.params import media_extension

_PENDING = {"", "processing", "queued", "running", "pending", "submitted", "modal"}
_DONE = {"completed", "succeeded", "success"}
_FAILED = {"failed", "error", "cancelled", "canceled"}
_KIND_EXTENSION = {"image": "png", "video": "mp4", "audio": "mp3"}
_KIND_URL_KEY = {"image": "image_urls", "video": "video_urls", "audio": "audio_urls"}


class ReapiError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | int | None = None,
        request_id: str = "",
        retry_after: float | None = None,
        credits: int | None = None,
        payload: dict | None = None,
    ):
        self.status = status
        self.code = "" if code is None else str(code)
        self.request_id = request_id
        self.retry_after = retry_after
        self.credits = credits
        self.payload = payload or {}
        bits = [message]
        if self.code:
            bits.append(f"code={self.code}")
        if request_id:
            bits.append(f"request_id={request_id}")
        super().__init__(" | ".join(bit for bit in bits if bit))


@dataclass
class ReapiResult:
    task_id: str
    kind: str
    model: str
    urls: list[str]
    data: bytes
    credits: int | None
    content_type: str
    extension: str
    raw: dict = field(default_factory=dict)


class ReapiClient:
    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        *,
        transport: httpx.BaseTransport | None = None,
        poll_interval: float = 3.0,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.transport = transport
        self.poll_interval = poll_interval

    def run(
        self,
        path: str,
        body: dict,
        *,
        kind: str,
        timeout: float,
        poll_interval: float | None = None,
    ) -> ReapiResult:
        if not self.api_key:
            raise ReapiError("REAPI_API_KEY or REAPI_KEY is required")
        submit = self._request("POST", join_url(self.base_url, path), json=body, timeout=60.0)
        task_id = str(submit.get("id") or "")
        if not task_id:
            raise ReapiError("reAPI submit response missing task id", payload=submit)
        state = str(submit.get("status") or "").lower()
        task = submit if state in _DONE or state in _FAILED else self.poll(
            task_id,
            timeout=timeout,
            interval=self.poll_interval if poll_interval is None else poll_interval,
        )
        state = str(task.get("status") or "").lower()
        credits = credits_of(task)
        if state in _FAILED:
            code, message, request_id = _error_parts(task)
            raise ReapiError(
                message or f"reAPI task {task_id} failed",
                code=code,
                request_id=request_id,
                credits=credits,
                payload=task,
            )
        if state not in _DONE:
            raise ReapiError(
                f"reAPI task {task_id} ended with status={state or 'unknown'}",
                credits=credits,
                payload=task,
            )
        urls = output_urls(task, kind)
        if not urls:
            raise ReapiError(f"reAPI task {task_id} completed without an output URL", credits=credits, payload=task)
        data, content_type = self.download(urls[0])
        return ReapiResult(
            task_id=task_id,
            kind=kind,
            model=str(task.get("model") or body.get("model") or ""),
            urls=urls,
            data=data,
            credits=credits,
            content_type=content_type,
            extension=media_extension(urls[0], content_type, _KIND_EXTENSION.get(kind, "bin")),
            raw=task,
        )

    def poll(self, task_id: str, *, timeout: float, interval: float) -> dict:
        deadline = time.monotonic() + timeout
        last: dict | None = None
        while True:
            if last is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(max(interval, 0.0), remaining))
                if time.monotonic() >= deadline:
                    break
            try:
                last = self._request(
                    "GET",
                    join_url(self.base_url, f"tasks/{task_id}"),
                    timeout=30.0,
                )
            except ReapiError as exc:
                if exc.status != 429 or time.monotonic() >= deadline:
                    raise
                remaining = deadline - time.monotonic()
                wait = exc.retry_after if exc.retry_after and exc.retry_after > 0 else interval
                time.sleep(min(wait, remaining, 30.0))
                continue
            state = str(last.get("status") or "").lower()
            if state in _DONE or state in _FAILED or state not in _PENDING:
                return last
        raise TimeoutError(f"Timed out polling reAPI task {task_id}")

    def download(self, url: str, *, timeout: float = 300.0) -> tuple[bytes, str]:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        with httpx.Client(timeout=timeout, transport=self.transport, follow_redirects=True) as client:
            response = client.get(url, headers=headers)
        if response.status_code >= 400:
            raise ReapiError(
                f"reAPI output download failed: HTTP {response.status_code}",
                status=response.status_code,
            )
        content_type = response.headers.get("content-type", "")
        return response.content, content_type

    def _request(
        self,
        method: str,
        url: str,
        *,
        json: Any = None,
        timeout: float,
    ) -> dict:
        headers = {"Accept": "application/json"}
        if json is not None:
            headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        with httpx.Client(timeout=timeout, transport=self.transport, follow_redirects=True) as client:
            response = client.request(method, url, json=json, headers=headers)
        payload = _json_or_text(response)
        if response.status_code == 429:
            code, message, request_id = _error_parts(payload)
            raise ReapiError(
                message or "reAPI rate limited",
                status=429,
                code=code or "50001",
                request_id=request_id,
                retry_after=_retry_after(response),
                payload=payload if isinstance(payload, dict) else {},
            )
        if response.status_code >= 400:
            code, message, request_id = _error_parts(payload)
            raise ReapiError(
                message or f"reAPI HTTP {response.status_code}",
                status=response.status_code,
                code=code,
                request_id=request_id,
                payload=payload if isinstance(payload, dict) else {},
            )
        if not isinstance(payload, dict):
            raise ReapiError("reAPI response was not a JSON object", status=response.status_code)
        return payload


def credits_of(payload: dict | None) -> int | None:
    usage = payload.get("usage") if isinstance(payload, dict) else None
    if isinstance(usage, dict) and "credits" in usage:
        return usage.get("credits")
    return None


def output_urls(task: dict, kind: str) -> list[str]:
    output = task.get("output") or {}
    if not isinstance(output, dict):
        return []
    key = _KIND_URL_KEY.get(kind)
    values = output.get(key) or [] if key else []
    if isinstance(values, str):
        values = [values]
    return [str(url) for url in values if url]


def _json_or_text(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return {"error": {"message": (response.text or "")[:500]}}


def _error_parts(payload: Any) -> tuple[str, str, str]:
    if not isinstance(payload, dict):
        return "", str(payload)[:500], ""
    err = payload.get("error")
    if isinstance(err, dict):
        code = err.get("code")
        message = err.get("message") or err.get("status") or ""
        request_id = err.get("request_id") or ""
        return ("" if code is None else str(code)), str(message), str(request_id)
    if err:
        return "", str(err)[:500], ""
    return "", "", ""


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(float(raw), 0.0)
    except ValueError:
        return None
