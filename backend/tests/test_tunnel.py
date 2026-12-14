import json
import os
import subprocess
import sys

from botocore.exceptions import ClientError

from app.core.config import ConfigurationError, _validate_storage, Settings, reset_settings
from app.services.storage.store import public_url
from app.services.storage import tunnel as tunnel_mod
from app.services.storage.tunnel import (
    ensure_project_public_read,
    live_public_base,
    parse_quick_tunnel_url,
    project_read_policy,
    public_base_for,
    resolve_cloudflared,
    state_path,
)


class TestTunnelUrl:
    def test_parse_boxed_quick_tunnel_log(self):
        log = (
            "INF Requesting new quick Tunnel on trycloudflare.com...\n"
            "INF |  https://random-name.trycloudflare.com                                                     |\n"
        )
        assert parse_quick_tunnel_url(log) == "https://random-name.trycloudflare.com"

    def test_parse_misses_rate_limit(self):
        assert parse_quick_tunnel_url("quick tunnel provisioning failed with status 429") == ""

    def test_public_base_includes_bucket(self):
        assert (
            public_base_for("https://random-name.trycloudflare.com/", "anime-workflow")
            == "https://random-name.trycloudflare.com/anime-workflow"
        )

    def test_policy_is_get_only(self):
        policy = json.loads(project_read_policy("anime-workflow"))
        statement = policy["Statement"][0]
        assert statement["Action"] == ["s3:GetObject"]
        assert statement["Resource"] == ["arn:aws:s3:::anime-workflow/projects/*"]
        assert "s3:ListBucket" not in json.dumps(policy)
        assert "s3:PutObject" not in json.dumps(policy)


class _PolicyClient:
    def __init__(self, fail_first=False):
        self.fail_first = fail_first
        self.calls = []

    def put_bucket_policy(self, Bucket, Policy):
        self.calls.append(("put", Bucket, Policy))
        if self.fail_first:
            self.fail_first = False
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "BlockPublicPolicy"}},
                "PutBucketPolicy",
            )

    def delete_public_access_block(self, Bucket):
        self.calls.append(("unblock", Bucket))


class TestPublicRead:
    def test_puts_policy(self):
        client = _PolicyClient()
        ensure_project_public_read(client, "anime-workflow")
        assert client.calls[0][0] == "put"
        assert "projects/*" in client.calls[0][2]

    def test_clears_public_access_block_and_retries(self):
        client = _PolicyClient(fail_first=True)
        ensure_project_public_read(client, "anime-workflow")
        assert [call[0] for call in client.calls] == ["put", "unblock", "put"]


class TestLiveBase:
    def test_public_url_reads_running_tunnel(self, monkeypatch, tmp_path):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_BUCKET", "anime-workflow")
        monkeypatch.setenv("S3_ACCESS_KEY", "k")
        monkeypatch.setenv("S3_SECRET_KEY", "s")
        monkeypatch.setenv("CLOUDFLARED_TUNNEL", "true")
        monkeypatch.delenv("S3_PUBLIC_BASE_URL", raising=False)
        state = tmp_path / "tunnel.json"
        monkeypatch.setenv("CLOUDFLARED_STATE", str(state))
        state.write_text(
            json.dumps(
                {
                    "pid": os.getpid(),
                    "public_base": "https://demo.trycloudflare.com/anime-workflow",
                }
            )
        )
        reset_settings()
        assert (
            public_url("projects/p/still/a.png")
            == "https://demo.trycloudflare.com/anime-workflow/projects/p/still/a.png"
        )
        assert state_path() == state

    def test_explicit_public_url_wins(self, monkeypatch, tmp_path):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_BUCKET", "anime-workflow")
        monkeypatch.setenv("S3_ACCESS_KEY", "k")
        monkeypatch.setenv("S3_SECRET_KEY", "s")
        monkeypatch.setenv("CLOUDFLARED_TUNNEL", "true")
        monkeypatch.setenv("S3_PUBLIC_BASE_URL", "https://cdn.example/anime-workflow")
        state = tmp_path / "tunnel.json"
        monkeypatch.setenv("CLOUDFLARED_STATE", str(state))
        state.write_text(json.dumps({"pid": os.getpid(), "public_base": "https://demo.trycloudflare.com/anime-workflow"}))
        reset_settings()
        assert public_url("projects/p/still/a.png") == "https://cdn.example/anime-workflow/projects/p/still/a.png"

    def test_dead_tunnel_is_ignored(self, monkeypatch, tmp_path):
        proc = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"])
        proc.wait()
        monkeypatch.setenv("CLOUDFLARED_STATE", str(tmp_path / "tunnel.json"))
        (tmp_path / "tunnel.json").write_text(
            json.dumps({"pid": proc.pid, "public_base": "https://demo.trycloudflare.com/anime-workflow"})
        )
        assert live_public_base() == ""

    def test_flag_off_ignores_state(self, monkeypatch, tmp_path):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_ACCESS_KEY", "k")
        monkeypatch.setenv("S3_SECRET_KEY", "s")
        monkeypatch.delenv("S3_PUBLIC_BASE_URL", raising=False)
        monkeypatch.delenv("CLOUDFLARED_TUNNEL", raising=False)
        monkeypatch.setenv("CLOUDFLARED_STATE", str(tmp_path / "tunnel.json"))
        (tmp_path / "tunnel.json").write_text(
            json.dumps({"pid": os.getpid(), "public_base": "https://demo.trycloudflare.com/anime-workflow"})
        )
        reset_settings()
        assert public_url("projects/p/still/a.png") == ""


class TestConfig:
    def test_tunnel_requires_s3(self):
        settings = Settings(_env_file=None, storage_backend="local", cloudflared_tunnel=True)
        try:
            _validate_storage(settings)
            raise AssertionError("expected configuration error")
        except ConfigurationError as exc:
            assert "CLOUDFLARED_TUNNEL" in str(exc)

    def test_resolve_local_binary(self, tmp_path, monkeypatch):
        binary = tmp_path / "bin" / "cloudflared"
        binary.parent.mkdir()
        binary.write_text("#!/bin/sh\n")
        binary.chmod(0o755)
        assert resolve_cloudflared(str(binary)) == str(binary)
        monkeypatch.setattr(tunnel_mod.shutil, "which", lambda name: None)
        home = tmp_path / "home"
        monkeypatch.setattr(tunnel_mod.Path, "home", staticmethod(lambda: home))
        local = home / ".local" / "bin"
        local.mkdir(parents=True)
        (local / "cloudflared").write_text("")
        assert resolve_cloudflared("cloudflared") == str(local / "cloudflared")
