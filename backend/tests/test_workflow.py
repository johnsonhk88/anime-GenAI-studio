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

    def test_upload_and_media(self, test_client):
        project = test_client.post("/api/projects", json={"title": "Upload"}).json()
        resp = test_client.post(
            f"/api/projects/{project['id']}/assets?kind=source_still",
            files={"file": ("hero.png", b"\x89PNG\r\n\x1a\n" + b"x" * 16, "image/png")},
        )
        assert resp.status_code == 200
        asset = resp.json()["asset"]
        assert asset["kind"] == "source_still"
        assert asset["url"].startswith("/api/media/")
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
