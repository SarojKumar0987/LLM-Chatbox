"""Document storage on top of a FileStorage backend (local disk).

- Keys are generated here, never taken from user input: documents/<user>/<document>/
  <random><ext>. Clients never see keys or paths.
- Direct uploads: a PUT to /api/uploads/<token> with a short-lived signed token.
- Quarantine moves a file under quarantine/ where nothing processes it.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.core.config import settings
from app.core.security import create_token, verify_token
from app.responses.exceptions import UnauthorizedException
from app.services.storage.base_storage import FileStorage, UploadTarget

DOCUMENTS_PREFIX = "documents/"
QUARANTINE_PREFIX = "quarantine/"


@dataclass(frozen=True)
class UploadGrant:
    user_id: uuid.UUID
    document_id: uuid.UUID
    key: str
    max_bytes: int
    content_type: str


class StorageService:
    def __init__(self, storage: FileStorage):
        self.storage = storage

    @property
    def backend(self) -> str:
        return self.storage.name

    @staticmethod
    def document_key(user_id: uuid.UUID, document_id: uuid.UUID, extension: str) -> str:
        return f"{DOCUMENTS_PREFIX}{user_id}/{document_id}/{secrets.token_hex(8)}{extension}"

    @staticmethod
    def quarantine_key(key: str) -> str:
        return QUARANTINE_PREFIX + key.removeprefix(DOCUMENTS_PREFIX)

    async def upload_target(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        key: str,
        content_type: str,
        max_bytes: int,
    ) -> UploadTarget:
        ttl = settings.DOCUMENT_UPLOAD_URL_TTL_SECONDS
        target = await self.storage.presigned_upload(key, content_type, max_bytes, ttl)
        if target is not None:
            return target
        token, expires_at = create_token(
            user_id,
            "upload",
            timedelta(seconds=ttl),
            {
                "doc": str(document_id),
                "key": key,
                "max": max_bytes,
                "ct": content_type,
            },
        )
        base = settings.PUBLIC_API_URL.rstrip("/") + settings.API_PREFIX
        return UploadTarget(
            method="PUT",
            url=f"{base}/uploads/{token}",
            expires_at=expires_at,
            headers={"Content-Type": content_type},
        )

    @staticmethod
    def read_upload_token(token: str) -> UploadGrant:
        claims: dict[str, Any] = verify_token(token, "upload")
        try:
            return UploadGrant(
                uuid.UUID(claims["sub"]),
                uuid.UUID(claims["doc"]),
                str(claims["key"]),
                int(claims["max"]),
                str(claims["ct"]),
            )
        except (KeyError, ValueError) as exc:
            raise UnauthorizedException("Invalid upload token") from exc

    async def read(self, key: str) -> bytes:
        return await self.storage.read(key)

    async def size(self, key: str) -> int | None:
        stat = await self.storage.stat(key)
        return stat.size if stat else None

    async def save(self, key: str, data: bytes, content_type: str) -> None:
        await self.storage.save(key, data, content_type)

    async def quarantine(self, key: str) -> str:
        destination = self.quarantine_key(key)
        await self.storage.move(key, destination)
        return destination

    async def delete(self, *keys: str) -> None:
        for key in keys:
            await self.storage.delete(key)

    async def download_url(self, key: str, file_name: str) -> str | None:
        return await self.storage.presigned_download(
            key, file_name, settings.DOCUMENT_UPLOAD_URL_TTL_SECONDS
        )
