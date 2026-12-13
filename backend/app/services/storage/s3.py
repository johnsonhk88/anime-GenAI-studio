from __future__ import annotations

from pathlib import Path
from tempfile import gettempdir

from app.core.config import get_settings
from app.services.storage.keys import guess_content_type
from app.services.storage.store import StorageError, StoredObject, media_url, normalize_key


class S3Store:
    def __init__(self, client=None, bucket: str | None = None):
        settings = get_settings()
        self.bucket = bucket or settings.s3_bucket
        self._client = client
        self._ensured = client is not None

    @property
    def client(self):
        if self._client is None:
            import boto3
            from botocore.config import Config

            settings = get_settings()
            kwargs = {
                "aws_access_key_id": settings.s3_access_key,
                "aws_secret_access_key": settings.s3_secret_key,
                "region_name": settings.s3_region,
                "config": Config(s3={"addressing_style": "path"}),
            }
            if settings.s3_endpoint_url:
                kwargs["endpoint_url"] = settings.s3_endpoint_url
            self._client = boto3.client("s3", **kwargs)
        return self._client

    def _ensure_bucket(self) -> None:
        if self._ensured:
            return
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)
        self._ensured = True

    def put(self, key: str, data: bytes, content_type: str = "") -> StoredObject:
        key = normalize_key(key)
        ctype = content_type or guess_content_type(key)
        self._ensure_bucket()
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=ctype)
        return StoredObject(key=key, content_type=ctype, size=len(data), url=media_url(key))

    def get(self, key: str) -> bytes:
        key = normalize_key(key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise FileNotFoundError(key) from exc
        return response["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            key = normalize_key(key)
        except StorageError:
            return False
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False

    def delete(self, key: str) -> None:
        key = normalize_key(key)
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def delete_prefix(self, prefix: str) -> None:
        prefix = normalize_key(prefix).rstrip("/") + "/"
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            objects = [{"Key": item["Key"]} for item in page.get("Contents") or []]
            if objects:
                self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})

    def url(self, key: str) -> str:
        return media_url(key)

    def stat(self, key: str) -> StoredObject:
        key = normalize_key(key)
        try:
            head = self.client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise FileNotFoundError(key) from exc
        return StoredObject(
            key=key,
            content_type=head.get("ContentType") or guess_content_type(key),
            size=int(head.get("ContentLength") or 0),
            url=media_url(key),
        )

    def local_path(self, key: str) -> Path | None:
        key = normalize_key(key)
        dest = Path(gettempdir()) / "anime-workflow-s3" / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.get(key))
        return dest
