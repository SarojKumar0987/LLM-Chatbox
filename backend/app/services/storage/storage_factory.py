from app.core.config import Settings, settings
from app.services.storage.base_storage import FileStorage
from app.services.storage.local_storage import LocalFileStorage

_storage: FileStorage | None = None


def build_storage(config: Settings = settings) -> FileStorage:
    return LocalFileStorage(config.UPLOAD_DIR)


def get_storage() -> FileStorage:
    global _storage
    if _storage is None:
        _storage = build_storage()
    return _storage
