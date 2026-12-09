from io import BytesIO

from app.services.storage.keys import artifact_key
from app.services.storage.local import LocalStore
from app.services.storage.s3 import S3Store
from app.core.config import reset_settings
from app.services.storage.store import StorageError, media_url, normalize_key, public_url


class _FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType=""):
        self.objects[(Bucket, Key)] = {"Body": Body, "ContentType": ContentType, "ContentLength": len(Body)}

    def get_object(self, Bucket, Key):
        item = self.objects[(Bucket, Key)]
        return {"Body": BytesIO(item["Body"]), "ContentType": item["ContentType"]}

    def head_object(self, Bucket, Key):
        item = self.objects[(Bucket, Key)]
        return {"ContentType": item["ContentType"], "ContentLength": item["ContentLength"]}

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)

    def head_bucket(self, Bucket):
        return {}

    def create_bucket(self, Bucket):
        return {}


class TestKeys:
    def test_normalize_and_reject_traversal(self):
        assert normalize_key("/projects/a/still/x.png") == "projects/a/still/x.png"
        try:
            normalize_key("../secret")
            raise AssertionError("expected invalid key")
        except StorageError:
            pass

    def test_artifact_key_shape(self):
        key = artifact_key("proj-1", "vo", "Narrator Take.wav")
        assert key.startswith("projects/")
        assert "/vo/" in key
        assert key.endswith(".wav")

    def test_media_url(self):
        assert media_url("projects/a/vo/x.wav") == "/api/media/projects/a/vo/x.wav"
        assert media_url("/api/media/already") == "/api/media/already"
        assert media_url("") == ""

    def test_public_url_passthrough_and_local_gap(self):
        reset_settings()
        assert public_url("https://cdn.example/a.png") == "https://cdn.example/a.png"
        assert public_url("projects/p/still/a.png") == ""

    def test_public_url_uses_s3_base(self, monkeypatch):
        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_PUBLIC_BASE_URL", "https://cdn.example/bucket/")
        monkeypatch.setenv("S3_ACCESS_KEY", "k")
        monkeypatch.setenv("S3_SECRET_KEY", "s")
        monkeypatch.setenv("MOCK_PROVIDERS", "true")
        reset_settings()
        assert public_url("projects/p/still/a.png") == "https://cdn.example/bucket/projects/p/still/a.png"


class TestLocalStore:
    def test_put_get_roundtrip(self, tmp_path):
        store = LocalStore(tmp_path)
        stored = store.put("projects/p/still/a.png", b"png-bytes", "image/png")
        assert stored.size == 9
        assert stored.url == "/api/media/projects/p/still/a.png"
        assert store.get("projects/p/still/a.png") == b"png-bytes"
        assert store.exists("projects/p/still/a.png")
        assert store.local_path("projects/p/still/a.png") == tmp_path / "projects/p/still/a.png"


class TestS3Store:
    def test_put_get_with_fake_client(self):
        fake = _FakeS3()
        store = S3Store(client=fake, bucket="anime-workflow")
        stored = store.put("projects/p/bgm/score.wav", b"RIFF", "audio/wav")
        assert stored.key == "projects/p/bgm/score.wav"
        assert store.get("projects/p/bgm/score.wav") == b"RIFF"
        assert store.exists("projects/p/bgm/score.wav")
        assert store.stat("projects/p/bgm/score.wav").size == 4
