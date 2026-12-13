"""Queue dispatch (inline vs bullmq) and worker execution."""

from unittest.mock import AsyncMock, patch

from app.core.config import reset_settings
from app.db.models import Job, Project
from app.db import session as db_session
from app.db.session import init_db
from app.queue.worker import execute_queued_job


class TestBullmqEnqueue:
    def test_chat_queues_jobs(self, test_client, monkeypatch):
        monkeypatch.setenv("QUEUE_BACKEND", "bullmq")
        reset_settings()
        with patch("app.queue.enqueue.enqueue_jobs", new_callable=AsyncMock) as enq:
            project = test_client.post("/api/projects", json={"title": "Queued"}).json()
            test_client.post(
                f"/api/projects/{project['id']}/messages",
                json={"content": "Kyoko works at a restaurant."},
            )
            resp = test_client.post(
                f"/api/projects/{project['id']}/messages",
                json={"content": "BGM: low drums under the rain."},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "queued" in data["message"]["content"]
        jobs = [job for job in data["project"]["jobs"] if job["type"] == "regen_bgm"]
        assert jobs
        assert all(job["status"] == "queued" for job in jobs)
        assert enq.await_count == 1

    def test_manual_job_queues(self, test_client, monkeypatch):
        monkeypatch.setenv("QUEUE_BACKEND", "bullmq")
        reset_settings()
        project = test_client.post("/api/projects", json={"title": "Mix"}).json()
        with patch("app.queue.enqueue.enqueue_jobs", new_callable=AsyncMock):
            mixed = test_client.post(
                f"/api/projects/{project['id']}/jobs",
                json={"type": "mix"},
            ).json()
        assert mixed["job"]["status"] == "queued"
        assert mixed["job"]["type"] == "mix"

    def test_queue_unavailable_marks_failed(self, test_client, monkeypatch):
        monkeypatch.setenv("QUEUE_BACKEND", "bullmq")
        reset_settings()
        project = test_client.post("/api/projects", json={"title": "Down"}).json()
        with patch(
            "app.queue.enqueue.enqueue_jobs",
            new_callable=AsyncMock,
            side_effect=RuntimeError("connection refused"),
        ):
            resp = test_client.post(
                f"/api/projects/{project['id']}/jobs",
                json={"type": "mix"},
            )
        assert resp.status_code == 503
        listing = test_client.get(f"/api/projects/{project['id']}").json()
        assert listing["jobs"][0]["status"] == "failed"
        assert "queue unavailable" in listing["jobs"][0]["error"]


class TestWorkerExecute:
    def test_execute_mix_job(self, monkeypatch, tmp_path):
        monkeypatch.setenv("QUEUE_BACKEND", "inline")
        monkeypatch.setenv("DB_ENGINE", "sqlite")
        monkeypatch.setenv("DB_NAME", str(tmp_path / "queue-worker.db"))
        reset_settings()
        init_db()
        db = db_session.SessionLocal()
        project = Project(title="Worker")
        db.add(project)
        db.flush()
        job = Job(project_id=project.id, type="mix", status="queued")
        db.add(job)
        db.commit()
        job_id = job.id
        db.close()

        result = execute_queued_job(job_id)
        assert result["status"] == "done"
        assert result["result"]["mix"]["duck_bgm_under_vo"] is True

        db = db_session.SessionLocal()
        stored = db.get(Job, job_id)
        assert stored.status == "done"
        db.close()

    def test_unknown_type_fails(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DB_ENGINE", "sqlite")
        monkeypatch.setenv("DB_NAME", str(tmp_path / "queue-unknown.db"))
        reset_settings()
        init_db()
        db = db_session.SessionLocal()
        project = Project(title="Bad")
        db.add(project)
        db.flush()
        job = Job(project_id=project.id, type="not_a_job", status="queued")
        db.add(job)
        db.commit()
        job_id = job.id
        db.close()

        try:
            execute_queued_job(job_id)
            raise AssertionError("expected failure")
        except RuntimeError as exc:
            assert "unknown job type" in str(exc)

        db = db_session.SessionLocal()
        stored = db.get(Job, job_id)
        assert stored.status == "failed"
        db.close()
