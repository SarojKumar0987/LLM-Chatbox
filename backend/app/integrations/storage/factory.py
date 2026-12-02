from app.core.config import Settings, settings
from app.integrations.storage.base import FileStorage
from app.integrations.storage.local import LocalFileStorage

_storage: FileStorage | None = None


def build_storage(config: Settings = settings) -> FileStorage:
    return LocalFileStorage(config.UPLOAD_DIR)


def get_storage() -> FileStorage:
    global _storage
    if _storage is None:
        _storage = build_storage()
    return _storage
