"""Document storage. Content is encrypted before it reaches the disk or bucket."""
import uuid
from pathlib import Path
from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.core.security import decrypt, encrypt


class Backend(Protocol):
    def write(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...  # FileNotFoundError if there is none
    def delete(self, key: str) -> None: ...


class LocalBackend:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("storage key escapes the storage directory")
        return path

    def write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(data)
        tmp.chmod(0o600)
        tmp.replace(path)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3Backend:
    def __init__(self):
        s = get_settings()
        self.bucket, self.extra = s.s3_bucket, {"ServerSideEncryption": "AES256"} if s.s3_server_side_encryption else {}
        self.s3 = boto3.client("s3", region_name=s.s3_region, endpoint_url=s.s3_endpoint_url,
                               config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 4, "mode": "standard"}))

    def write(self, key: str, data: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, **self.extra)

    def read(self, key: str) -> bytes:
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise FileNotFoundError(key) from exc
            raise

    def delete(self, key: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=key)


_backend: Backend | None = None


def backend() -> Backend:
    global _backend
    if _backend is None:
        s = get_settings()
        _backend = S3Backend() if s.storage_backend == "s3" else LocalBackend(s.storage_dir)
    return _backend


def put(key: str, data: bytes) -> None:
    backend().write(key, encrypt(data))


def get(key: str) -> bytes:
    return decrypt(backend().read(key))


def delete(key: str) -> None:
    backend().delete(key)
