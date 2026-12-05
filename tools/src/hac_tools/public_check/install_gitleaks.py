"""Download, verify (sha256) and install a gitleaks release binary."""

import hashlib
import io
import platform
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from hac_tools.public_check.model import PublicCheckError

RELEASES = "https://github.com/gitleaks/gitleaks/releases/download"
_ARCH = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}


class InstallError(PublicCheckError):
    """The gitleaks download could not be verified or unpacked."""


class Fetcher(Protocol):
    """Fetch the bytes behind a URL."""

    def get(self, url: str) -> bytes:
        """Return the response body of `url`."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Target:
    """Release asset names for one platform."""

    version: str
    os_name: str
    arch: str

    @property
    def tarball(self) -> str:
        """Asset file name."""
        return f"gitleaks_{self.version}_{self.os_name}_{self.arch}.tar.gz"

    @property
    def checksums(self) -> str:
        """Checksum list file name."""
        return f"gitleaks_{self.version}_checksums.txt"

    def url(self, name: str) -> str:
        """Download URL of a release asset."""
        return f"{RELEASES}/v{self.version}/{name}"


def detect_target(version: str, system: str | None = None, machine: str | None = None) -> Target:
    """Target for this machine (linux or darwin; x64 or arm64)."""
    os_name = (system or platform.system()).lower()
    arch = _ARCH.get((machine or platform.machine()).lower())
    if os_name not in {"linux", "darwin"} or arch is None:
        msg = f"install-gitleaks: unsupported platform {os_name}/{machine or platform.machine()}"
        raise InstallError(msg)
    return Target(version=version, os_name=os_name, arch=arch)


def expected_sha256(checksums: str, name: str) -> str:
    """Digest listed for `name` in a `<sha256>  <file>` checksum list."""
    for line in checksums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:  # noqa: PLR2004
            return parts[0].lower()
    msg = f"install-gitleaks: no checksum listed for {name}"
    raise InstallError(msg)


def verify_sha256(data: bytes, expected: str) -> None:
    """Raise InstallError unless `data` hashes to `expected`."""
    if hashlib.sha256(data).hexdigest() != expected:
        msg = "install-gitleaks: sha256 mismatch; refusing to install"
        raise InstallError(msg)


def extract_binary(tarball: bytes, dest: Path) -> Path:
    """Write the `gitleaks` member of the tarball into `dest` (executable)."""
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as archive:
        member = next((m for m in archive.getmembers() if m.isfile() and m.name == "gitleaks"), None)
        handle = archive.extractfile(member) if member is not None else None
        if handle is None:
            msg = "install-gitleaks: no `gitleaks` binary in the archive"
            raise InstallError(msg)
        payload = handle.read()
    dest.mkdir(parents=True, exist_ok=True)
    binary = dest / "gitleaks"
    binary.write_bytes(payload)
    binary.chmod(0o755)
    return binary


def install_gitleaks(fetcher: Fetcher, target: Target, dest: Path) -> Path:
    """Fetch tarball + checksums, verify, install; returns the binary path."""
    sums = fetcher.get(target.url(target.checksums)).decode("utf-8")
    tarball = fetcher.get(target.url(target.tarball))
    verify_sha256(tarball, expected_sha256(sums, target.tarball))
    return extract_binary(tarball, dest)


def append_github_path(github_path_file: Path, directory: Path) -> None:
    """Append `directory` to the file named by GITHUB_PATH."""
    with github_path_file.open("a", encoding="utf-8") as handle:
        handle.write(f"{directory}\n")
