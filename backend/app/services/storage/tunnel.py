"""Publish local RustFS through a Cloudflare quick tunnel.

Cloud image and video APIs download reference pictures by URL. Local engines do
not use this host. Run from backend/ and leave the process up:

    python -m app.tunnel

Set CLOUDFLARED_TUNNEL=true and leave S3_PUBLIC_BASE_URL empty. The API reads
the URL this process publishes. An explicit S3_PUBLIC_BASE_URL still wins.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)


def parse_quick_tunnel_url(text: str) -> str:
    match = _TUNNEL_URL.search(text or "")
    return match.group(0) if match else ""


def public_base_for(origin: str, bucket: str) -> str:
    return origin.rstrip("/") + "/" + bucket.strip("/")


def project_read_policy(bucket: str) -> str:
    body = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "PublicReadProjectObjects",
                "Effect": "Allow",
                "Principal": "*",
                "Action": ["s3:GetObject"],
                "Resource": [f"arn:aws:s3:::{bucket}/projects/*"],
            }
        ],
    }
    return json.dumps(body)


def state_path() -> Path:
    override = (os.environ.get("CLOUDFLARED_STATE") or "").strip()
    if override:
        return Path(override)
    return Path(tempfile.gettempdir()) / "anime-workflow-cloudflared.json"


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def live_public_base() -> str:
    """Public base published by a running `python -m app.tunnel`, or ""."""
    try:
        data = json.loads(state_path().read_text())
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    try:
        pid = int(data.get("pid") or 0)
    except (TypeError, ValueError):
        return ""
    if not _alive(pid):
        return ""
    base = str(data.get("public_base") or "").strip().rstrip("/")
    if not base.startswith("https://"):
        return ""
    return base


def write_state(*, pid: int, origin: str, public_base: str, target: str) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"pid": pid, "origin": origin, "public_base": public_base, "target": target}
    )
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(payload)
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def clear_state() -> None:
    try:
        state_path().unlink()
    except FileNotFoundError:
        return


def resolve_cloudflared(configured: str) -> str:
    name = (configured or "cloudflared").strip() or "cloudflared"
    path = Path(name)
    if path.is_file():
        return str(path)
    found = shutil.which(name)
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "cloudflared"
    if name == "cloudflared" and local.is_file():
        return str(local)
    raise FileNotFoundError(
        "cloudflared not found. Install it or set CLOUDFLARED_BIN. "
        "https://github.com/cloudflare/cloudflared/releases"
    )


def _public_block(exc: Exception) -> bool:
    code = ""
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        code = str((response.get("Error") or {}).get("Code") or "")
    text = f"{code} {exc}".lower()
    return "accessdenied" in text or "public" in text


def ensure_project_public_read(client, bucket: str) -> None:
    """Allow anonymous GET of projects/* so a cloud API can download a reference."""
    policy = project_read_policy(bucket)
    try:
        client.put_bucket_policy(Bucket=bucket, Policy=policy)
        return
    except Exception as exc:
        if not _public_block(exc):
            raise
    deleter = getattr(client, "delete_public_access_block", None)
    if callable(deleter):
        deleter(Bucket=bucket)
    client.put_bucket_policy(Bucket=bucket, Policy=policy)


def _s3_client(settings):
    import boto3
    from botocore.config import Config

    kwargs = {
        "aws_access_key_id": settings.s3_access_key,
        "aws_secret_access_key": settings.s3_secret_key,
        "region_name": settings.s3_region,
        "config": Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    }
    if settings.s3_endpoint_url:
        kwargs["endpoint_url"] = settings.s3_endpoint_url
    return boto3.client("s3", **kwargs)


def _pump(stream, lines: list[str], found: list[str]) -> None:
    for line in stream:
        lines.append(line)
        if not found:
            url = parse_quick_tunnel_url(line)
            if url:
                found.append(url)


def _wait_for_url(proc: subprocess.Popen[str], lines: list[str], found: list[str], timeout: float) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if found:
            return found[0]
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    url = parse_quick_tunnel_url("".join(lines))
    if url:
        return url
    detail = "".join(lines).strip() or "cloudflared exited before publishing a URL"
    raise RuntimeError(detail)


def _stop_recorded() -> None:
    pid = 0
    try:
        data = json.loads(state_path().read_text())
        pid = int(data.get("pid") or 0) if isinstance(data, dict) else 0
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pid = 0
    if _alive(pid):
        os.kill(pid, signal.SIGTERM)
        print(f"Stopped cloudflared pid {pid}.")
    else:
        print("No running cloudflared tunnel was recorded.")
    clear_state()


def _stop_process(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def run(argv: list[str] | None = None) -> int:
    from app.core.config import get_settings

    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["stop"]:
        _stop_recorded()
        return 0

    settings = get_settings()
    if settings.storage_backend != "s3":
        print("A cloudflared tunnel needs STORAGE_BACKEND=s3.", file=sys.stderr)
        return 1
    target = (settings.s3_endpoint_url or "").strip()
    if not target:
        print("S3_ENDPOINT_URL is required. Point it at RustFS, usually http://127.0.0.1:9100.", file=sys.stderr)
        return 1
    bucket = settings.s3_bucket.strip()
    try:
        binary = resolve_cloudflared(settings.cloudflared_bin)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        ensure_project_public_read(_s3_client(settings), bucket)
    except Exception as exc:
        print(f"Could not open anonymous read on projects/* ({exc}). The tunnel will still start.", file=sys.stderr)

    proc = subprocess.Popen(
        [binary, "tunnel", "--url", target, "--no-autoupdate"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: list[str] = []
    found: list[str] = []
    assert proc.stdout is not None
    thread = threading.Thread(target=_pump, args=(proc.stdout, lines, found), daemon=True)
    thread.start()
    try:
        origin = _wait_for_url(proc, lines, found, timeout=45)
    except KeyboardInterrupt:
        _stop_process(proc)
        return 0
    except Exception as exc:
        _stop_process(proc)
        print(str(exc), file=sys.stderr)
        return 1

    base = public_base_for(origin, bucket)
    write_state(pid=proc.pid, origin=origin, public_base=base, target=target)
    print(f"S3_PUBLIC_BASE_URL={base}")
    if (settings.s3_public_base_url or "").strip():
        print("S3_PUBLIC_BASE_URL is already set, so the API will keep using that value.")
    elif not settings.cloudflared_tunnel:
        print("Set CLOUDFLARED_TUNNEL=true and restart uvicorn so cloud jobs read this URL.")
    else:
        print("Cloud image and video jobs will use this URL. Local engines do not.")
    print("Leave this process running. Ctrl+C closes the tunnel.")
    try:
        code = proc.wait()
    except KeyboardInterrupt:
        _stop_process(proc)
        code = 0
    finally:
        clear_state()
    return int(code or 0)
