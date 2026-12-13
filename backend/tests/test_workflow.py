"""Workflow: chat → bible (scenes/objects/VO/BGM) → regen jobs."""


class TestWorkflowApi:
    def test_create_uses_default_mode_when_omitted(self, test_client, monkeypatch):
        from app.core.config import reset_settings

        monkeypatch.setenv("DEFAULT_MODE", "cloud")
        reset_settings()
        created = test_client.post("/api/projects", json={"title": "Cloud short"}).json()
        assert created["mode"] == "cloud"
        explicit = test_client.post("/api/projects", json={"title": "Local short", "mode": "local"}).json()
        assert explicit["mode"] == "local"

    def test_create_and_list_project(self, test_client):
        created = test_client.post("/api/projects", json={"title": "Temple short"}).json()
        assert created["title"] == "Temple short"
        assert created["panels"] == []
        listing = test_client.get("/api/projects").json()
        assert any(p["id"] == created["id"] for p in listing)

    def test_first_chat_bootstraps_bible(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Rain"}).json()
        resp = test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "Dark-fantasy 30s short, scarred swordsman vs temple spirit, rain."},
        )
        assert resp.status_code == 200
        data = resp.json()["project"]
        assert data["brief"]
        assert len(data["characters"]) >= 1
        assert len(data["scenes"]) >= 1
        assert len(data["objects"]) >= 1
        assert len(data["panels"]) >= 1
        assert len(data["vo_lines"]) >= 1
        assert len(data["music_cues"]) >= 1
        vo_jobs = [j for j in data["jobs"] if j["type"] == "regen_vo_audio"]
        bgm_jobs = [j for j in data["jobs"] if j["type"] == "regen_bgm"]
        assert vo_jobs and vo_jobs[0]["status"] == "done"
        assert bgm_jobs and bgm_jobs[0]["status"] == "done"
        assert data["music_cues"][0]["audio_path"]
        assert data["music_cues"][0]["audio_url"].startswith("/api/media/")
        assert data["vo_lines"][0]["takes"]
        audio = data["vo_lines"][0]["takes"][0]["audio_url"]
        media = test_client.get(audio)
        assert media.status_code == 200
        assert media.content[:4] == b"RIFF"

    def test_followup_vo_text_and_mix(self, test_client):
        project = test_client.post("/api/projects", json={"title": "VO"}).json()
        test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "A hero enters a ruined temple."},
        )
        follow = test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "VO text: The rain never stops on this stone."},
        ).json()["project"]
        assert any("rain never stops" in v["text"].lower() for v in follow["vo_lines"])

        mixed = test_client.post(
            f"/api/projects/{project['id']}/jobs",
            json={"type": "mix"},
        ).json()
        assert mixed["job"]["status"] == "done"
        assert mixed["job"]["result"]["mix"]["duck_bgm_under_vo"] is True

        fetched = test_client.get(
            f"/api/projects/{project['id']}/jobs/{mixed['job']['id']}"
        ).json()
        assert fetched["job"]["status"] == "done"

    def test_upload_requires_object_store(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Upload"}).json()
        resp = test_client.post(
            f"/api/projects/{project['id']}/assets?kind=source_still",
            files={"file": ("hero.png", b"\x89PNG\r\n\x1a\n" + b"x" * 16, "image/png")},
        )
        assert resp.status_code == 400
        assert "object storage" in resp.text

    def test_upload_and_media(self, test_client, monkeypatch, tmp_path):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_BUCKET", "anime-workflow")
        monkeypatch.setenv("S3_ACCESS_KEY", "minio")
        monkeypatch.setenv("S3_SECRET_KEY", "minio12345")
        from app.core.config import reset_settings
        from app.services.storage.local import LocalStore

        reset_settings()
        local = LocalStore(tmp_path / "objects")
        monkeypatch.setattr("app.services.storage.store.get_store", lambda: local)
        monkeypatch.setattr("app.api.media.get_store", lambda: local)
        project = test_client.post("/api/projects", json={"title": "Upload"}).json()
        resp = test_client.post(
            f"/api/projects/{project['id']}/assets?kind=source_still",
            files={"file": ("hero.png", b"\x89PNG\r\n\x1a\n" + b"x" * 16, "image/png")},
        )
        assert resp.status_code == 200
        asset = resp.json()["asset"]
        assert asset["kind"] == "source_still"
        assert asset["url"].startswith("/api/media/")
        assert asset["object_uri"].startswith("s3://anime-workflow/")
        fetched = test_client.get(asset["url"])
        assert fetched.status_code == 200
        assert fetched.content.startswith(b"\x89PNG")

    def test_panel_still_and_clip_jobs(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Shots"}).json()
        test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "A hero enters a ruined temple."},
        )
        loaded = test_client.get(f"/api/projects/{project['id']}").json()
        panel_id = loaded["panels"][0]["id"]
        still = test_client.post(
            f"/api/projects/{project['id']}/jobs",
            json={"type": "regen_panel_still", "target_id": panel_id},
        ).json()
        assert still["job"]["status"] == "done"
        clip = test_client.post(
            f"/api/projects/{project['id']}/jobs",
            json={"type": "regen_panel_clip", "target_id": panel_id},
        ).json()
        assert clip["job"]["status"] == "done"
        board = test_client.get(f"/api/projects/{project['id']}").json()
        panel = next(p for p in board["panels"] if p["id"] == panel_id)
        assert panel["still_url"].startswith("/api/media/")
        assert panel["clip_url"].startswith("/api/media/")
        assert test_client.get(panel["still_url"]).status_code == 200

    def test_media_rejects_traversal(self, test_client):
        resp = test_client.get("/api/media/../etc/passwd")
        assert resp.status_code in (400, 404)

    def test_missing_job_404(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Jobs"}).json()
        resp = test_client.get(f"/api/projects/{project['id']}/jobs/not-a-real-id")
        assert resp.status_code == 404

    def test_missing_project_404(self, test_client):
        resp = test_client.get("/api/projects/not-a-real-id")
        assert resp.status_code == 404

    def test_create_keeps_provider_and_model_pins(self, test_client):
        created = test_client.post(
            "/api/projects",
            json={
                "title": "Pinned",
                "mode": "local",
                "image_provider": "reapi",
                "image_model": "gpt-image-2.5-flare",
                "video_provider": "reapi",
                "video_model": "wan3.0-video",
            },
        )
        assert created.status_code == 200
        engine = created.json()["engine"]
        assert created.json()["mode"] == "local"
        assert engine["image"] == {
            "profile": "reapi",
            "model": "gpt-image-2.5-flare",
            "source": "project",
            "model_source": "project",
        }
        assert engine["video"]["profile"] == "reapi"
        assert engine["video"]["model"] == "wan3.0-video"
        assert engine["llm"]["profile"] == "lmstudio"

    def test_patch_engine_pins_and_mode_resets(self, test_client):
        project = test_client.post(
            "/api/projects", json={"title": "Engine", "mode": "cloud"}
        ).json()
        pinned = test_client.patch(
            f"/api/projects/{project['id']}",
            json={"image_provider": "reapi", "image_model": "gpt-image-2.5-flare"},
        )
        assert pinned.status_code == 200
        engine = pinned.json()["engine"]
        assert engine["image"]["profile"] == "reapi"
        assert engine["image"]["model"] == "gpt-image-2.5-flare"
        assert engine["image"]["source"] == "project"

        reset = test_client.patch(
            f"/api/projects/{project['id']}", json={"mode": "hybrid"}
        )
        engine = reset.json()["engine"]
        assert reset.json()["mode"] == "hybrid"
        assert engine["image"]["profile"] == "vllm_omni"
        assert engine["image"]["source"] == "mode"

    def test_patch_rejects_unknown_engine(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Bad"}).json()
        resp = test_client.patch(
            f"/api/projects/{project['id']}",
            json={"image_provider": "not-a-provider"},
        )
        assert resp.status_code == 422
        bad_mode = test_client.patch(
            f"/api/projects/{project['id']}", json={"mode": "not-a-mode"}
        )
        assert bad_mode.status_code == 422

    def test_engine_catalog_and_curated_models(self, test_client, monkeypatch):
        catalog = test_client.get("/api/engines")
        assert catalog.status_code == 200
        data = catalog.json()
        assert data["modes"]["cloud"]["image"] == "reapi"
        assert any(p["id"] == "reapi" for p in data["slots"]["image"])
        monkeypatch.setattr(
            "app.api.engines.provider_catalog",
            lambda kind, profile: ([], "", "offline"),
        )
        models = test_client.get("/api/engines/image/reapi/models?q=flare")
        assert models.status_code == 200
        assert models.json()["models"] == ["gpt-image-2.5-flare"]
        assert models.json()["source"] == "curated"

    def test_step_chat_and_render_settings(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Steps"}).json()
        early = test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "Make a picture", "step": "shot_image"},
        )
        assert early.status_code == 200
        assert "Story step" in early.json()["message"]["content"]
        assert early.json()["project"]["characters"] == []

        rendered = test_client.patch(
            f"/api/projects/{project['id']}",
            json={"render": {"image_size": "1536x1024", "video_resolution": "480p", "video_aspect": "9:16"}},
        )
        assert rendered.status_code == 200
        assert rendered.json()["render"]["image_size"] == "1536x1024"
        assert rendered.json()["render"]["video_resolution"] == "480p"
        bad = test_client.patch(
            f"/api/projects/{project['id']}",
            json={"render": {"video_resolution": "8k"}},
        )
        assert bad.status_code == 422

    def test_rename_project(self, test_client):
        project = test_client.post("/api/projects", json={"title": "New short"}).json()
        renamed = test_client.patch(
            f"/api/projects/{project['id']}",
            json={"title": "Temple rain"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Temple rain"
        listing = test_client.get("/api/projects").json()
        assert any(row["id"] == project["id"] and row["title"] == "Temple rain" for row in listing)
        blank = test_client.patch(f"/api/projects/{project['id']}", json={"title": "  "})
        assert blank.status_code == 422

    def test_still_fallback_marks_job_failed(self, test_client, monkeypatch):
        project = test_client.post("/api/projects", json={"title": "Fallback"}).json()
        test_client.post(
            f"/api/projects/{project['id']}/messages",
            json={"content": "A hero enters a ruined temple."},
        )
        loaded = test_client.get(f"/api/projects/{project['id']}").json()
        panel_id = loaded["panels"][0]["id"]

        def fake_generate(*args, **kwargs):
            return {
                "image_path": "projects/test/still/fallback.png",
                "image_url": "/api/media/projects/test/still/fallback.png",
                "provider": "reapi",
                "model": "gpt-image-2.5-flare",
                "error": "provider exploded",
                "fallback": "mock",
            }

        monkeypatch.setattr(
            "app.agents.tools.reference.generate_reference_image", fake_generate
        )
        resp = test_client.post(
            f"/api/projects/{project['id']}/jobs",
            json={"type": "regen_panel_still", "target_id": panel_id},
        )
        job = resp.json()["job"]
        assert job["status"] == "failed"
        assert "provider exploded" in job["error"]
        assert job["result"]["stills"][0]["provider"] == "reapi"
