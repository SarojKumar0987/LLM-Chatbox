"""Files on local disk (development). Writes go to a temporary file first and are renamed
into place, so a failed or oversized upload never leaves a partial file."""

import asyncio
import os
import uuid
from collections.abc import AsyncIterable, AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from app.responses.exceptions import NotFoundException, PayloadTooLargeException
from app.services.storage.base_storage import FileStorage, StoredObject


class LocalFileStorage(FileStorage):
    name = "local"

    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError("Invalid storage key")
        return path

    def _tmp(self, path: Path) -> Path:
        return path.with_name(f".{path.name}.{uuid.uuid4().hex}.part")

    async def save(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        tmp = self._tmp(path)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            os.replace(tmp, path)

        await asyncio.to_thread(write)

    async def save_stream(
        self,
        key: str,
        chunks: AsyncIterable[bytes],
        content_type: str,
        max_bytes: int,
    ) -> int:
        path = self._path(key)
        tmp = self._tmp(path)
        await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
        size = 0
        handle = await asyncio.to_thread(open, tmp, "wb")
        try:
            async for chunk in chunks:
                size += len(chunk)
                if size > max_bytes:
                    raise PayloadTooLargeException(
                        "The upload is larger than declared",
                        {"max_bytes": max_bytes},
                    )
                await asyncio.to_thread(handle.write, chunk)
            await asyncio.to_thread(handle.close)
            await asyncio.to_thread(os.replace, tmp, path)
        except BaseException:
            handle.close()
            tmp.unlink(missing_ok=True)
            raise
        return size

    async def read(self, key: str) -> bytes:
        path = self._path(key)
        if not path.is_file():
            raise NotFoundException("File not found")
        return await asyncio.to_thread(path.read_bytes)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    async def stat(self, key: str) -> StoredObject | None:
        path = self._path(key)

        def info() -> StoredObject | None:
            if not path.is_file():
                return None
            st = path.stat()
            return StoredObject(
                key, st.st_size, datetime.fromtimestamp(st.st_mtime, UTC)
            )

        return await asyncio.to_thread(info)

    async def list(self, prefix: str) -> AsyncIterator[StoredObject]:
        base = self._path(prefix.rstrip("/") + "/x").parent if prefix else self.root

        def walk() -> list[StoredObject]:
            if not base.is_dir():
                return []
            found = []
            for path in base.rglob("*"):
                if path.is_file() and not path.name.endswith(".part"):
                    st = path.stat()
                    found.append(
                        StoredObject(
                            path.relative_to(self.root).as_posix(),
                            st.st_size,
                            datetime.fromtimestamp(st.st_mtime, UTC),
                        )
                    )
            return found

        for item in await asyncio.to_thread(walk):
            yield item

    async def move(self, source: str, destination: str) -> None:
        src, dst = self._path(source), self._path(destination)

        def rename() -> None:
            if not src.is_file():
                raise NotFoundException("File not found")
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)

        await asyncio.to_thread(rename)
