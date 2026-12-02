import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEY_DIR = Path(__file__).resolve().parents[1] / "keys"


def restrict_windows_path(path: Path, *, directory: bool = False) -> None:
    script = r"""
$ErrorActionPreference = 'Stop'
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$scope = if ($env:CHATBOT_JWT_ACL_DIR -eq '1') { '(OI)(CI)' } else { '' }
& "$env:SystemRoot\System32\icacls.exe" $env:CHATBOT_JWT_ACL_PATH /inheritance:r /grant:r ('*{0}:{1}F' -f $sid, $scope)
exit $LASTEXITCODE
"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env={
            **os.environ,
            "CHATBOT_JWT_ACL_PATH": str(path),
            "CHATBOT_JWT_ACL_DIR": str(int(directory)),
        },
        capture_output=True,
        check=True,
    )


def generate_key_pair(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    private_path = directory / "private_key.pem"
    public_path = directory / "public_key.pem"
    if private_path.exists() or public_path.exists():
        raise FileExistsError(
            "An RSA key already exists. Existing files were preserved."
        )

    with TemporaryDirectory(dir=directory) as scratch:
        staging = Path(scratch)
        if os.name == "nt":
            restrict_windows_path(staging, directory=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private = staging / private_path.name
        public = staging / public_path.name
        with open(private, "wb", opener=_private_opener) as handle:
            handle.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        public.write_bytes(
            key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        if os.name == "nt":
            restrict_windows_path(private)
        os.link(private, private_path)
        try:
            os.link(public, public_path)
        except OSError:
            private_path.unlink()
            raise


def _private_opener(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


if __name__ == "__main__":
    try:
        generate_key_pair(KEY_DIR)
    except FileExistsError as exc:
        raise SystemExit(str(exc)) from None
    print("Created local RS256 key pair.")
