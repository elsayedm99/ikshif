"""Signed offline update bundles.

Clinics update by USB stick or a brief connection, so an update must prove on
its own that it is genuine and complete. A bundle is a ``.tar.gz`` with:

- ``manifest.json``: name, version, creation time and the SHA-256 of every file
- ``manifest.sig``: an Ed25519 signature of the manifest, base64-encoded
- ``files/...``: the payload (prompts, playbook pages, model files, ...)

A box holds only the maintainers' public key. It refuses any bundle whose
signature or file hashes do not match, and it never extracts paths that would
escape the destination folder.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

MANIFEST = "manifest.json"
SIGNATURE = "manifest.sig"
PAYLOAD = "files"


class BundleError(Exception):
    """The bundle is not genuine, not complete, or not safe to apply."""


@dataclass(frozen=True)
class Manifest:
    name: str
    version: str
    created: str
    files: list[dict]

    def canonical(self) -> bytes:
        body = {
            "name": self.name,
            "version": self.version,
            "created": self.created,
            "files": self.files,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def generate_keypair(directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    private = Ed25519PrivateKey.generate()
    priv_path, pub_path = directory / "signing-key.pem", directory / "signing-key.pub.pem"
    priv_path.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    os.chmod(priv_path, 0o600)
    pub_path.write_bytes(
        private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    return priv_path, pub_path


def _load_private(path: Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise BundleError("Signing key must be an Ed25519 private key")
    return key


def _load_public(path: Path) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise BundleError("Trusted key must be an Ed25519 public key")
    return key


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_bundle(source: Path, out: Path, private_key: Path, name: str, version: str) -> Manifest:
    source = Path(source)
    files = sorted(p for p in source.rglob("*") if p.is_file())
    if not files:
        raise BundleError(f"No files to bundle in {source}")
    entries = [
        {"path": p.relative_to(source).as_posix(), "sha256": _sha256(p), "size": p.stat().st_size}
        for p in files
    ]
    manifest = Manifest(
        name=name,
        version=version,
        created=datetime.now(UTC).isoformat(timespec="seconds"),
        files=entries,
    )
    signature = _load_private(private_key).sign(manifest.canonical())

    out.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out, "w:gz") as tar:
        _add_bytes(tar, MANIFEST, manifest.canonical())
        _add_bytes(tar, SIGNATURE, base64.b64encode(signature))
        for path, entry in zip(files, entries, strict=True):
            tar.add(path, arcname=f"{PAYLOAD}/{entry['path']}", recursive=False)
    return manifest


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(datetime.now(UTC).timestamp())
    tar.addfile(info, io.BytesIO(data))


def _safe_member_path(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise BundleError(f"Unsafe path in bundle: {name}")
    return path


def verify_bundle(bundle: Path, public_key: Path) -> Manifest:
    """Check signature and every file hash. Returns the manifest, or raises BundleError."""
    try:
        with tarfile.open(bundle, "r:gz") as tar:
            members = {m.name: m for m in tar.getmembers()}
            for m in members.values():
                _safe_member_path(m.name)
                if not (m.isfile() or m.isdir()):
                    raise BundleError(f"Links and special files are not allowed: {m.name}")
            if MANIFEST not in members or SIGNATURE not in members:
                raise BundleError("Bundle has no manifest or signature")
            raw_manifest = tar.extractfile(members[MANIFEST]).read()
            signature = base64.b64decode(tar.extractfile(members[SIGNATURE]).read())
            try:
                _load_public(public_key).verify(signature, raw_manifest)
            except InvalidSignature as exc:
                raise BundleError("Signature does not match the trusted key") from exc

            data = json.loads(raw_manifest)
            manifest = Manifest(data["name"], data["version"], data["created"], data["files"])
            listed = {f"{PAYLOAD}/{f['path']}" for f in manifest.files}
            present = {n for n, m in members.items() if n.startswith(f"{PAYLOAD}/") and m.isfile()}
            if listed != present:
                raise BundleError("Files in the bundle do not match the signed manifest")
            for entry in manifest.files:
                _safe_member_path(entry["path"])
                fh = tar.extractfile(members[f"{PAYLOAD}/{entry['path']}"])
                digest = hashlib.sha256()
                for block in iter(lambda fh=fh: fh.read(1 << 20), b""):
                    digest.update(block)
                if digest.hexdigest() != entry["sha256"]:
                    raise BundleError(f"File was altered after signing: {entry['path']}")
            return manifest
    except (tarfile.TarError, OSError, KeyError, ValueError) as exc:
        raise BundleError(f"Cannot read bundle: {exc}") from exc


def apply_bundle(bundle: Path, public_key: Path, destination: Path) -> Path:
    """Verify, then install into ``destination/<name>-<version>`` and point ``current`` at it."""
    manifest = verify_bundle(bundle, public_key)
    safe_name = "".join(
        c for c in f"{manifest.name}-{manifest.version}" if c.isalnum() or c in "-_."
    )
    target = Path(destination) / "versions" / safe_name
    if target.exists():
        raise BundleError(f"Version already installed: {target}")
    staging = target.with_name(target.name + ".partial")
    staging.mkdir(parents=True, exist_ok=False)
    with tarfile.open(bundle, "r:gz") as tar:
        for entry in manifest.files:
            rel = _safe_member_path(entry["path"])
            out = staging / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(f"{PAYLOAD}/{entry['path']}")
            with out.open("wb") as fh:
                for block in iter(lambda src=src: src.read(1 << 20), b""):
                    fh.write(block)
    staging.rename(target)
    pointer = Path(destination) / "current"
    tmp = pointer.with_suffix(".tmp")
    tmp.write_text(safe_name + "\n", encoding="utf-8")
    os.replace(tmp, pointer)
    return target
