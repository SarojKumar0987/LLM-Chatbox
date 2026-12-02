import pytest

from app.core.config import settings
from scripts.generate_jwt_keys import generate_key_pair


@pytest.fixture(scope="session", autouse=True)
def jwt_test_keys(tmp_path_factory):
    directory = tmp_path_factory.mktemp("jwt")
    generate_key_pair(directory)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "JWT_PRIVATE_KEY_PATH", directory / "private_key.pem")
        patch.setattr(settings, "JWT_PUBLIC_KEY_PATH", directory / "public_key.pem")
        yield
