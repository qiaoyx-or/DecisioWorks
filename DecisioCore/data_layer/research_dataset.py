# Copyright (C) 2024-2026 DecisioWorks (???). All rights reserved.
# DecisioWorks - openaps@163.com

"""Research-edition encrypted dataset loader.

Research releases keep the customer-facing business reference as
``DataSets/.../data.db`` but do not ship that file as the runtime data source.
Instead, each authorized dataset is stored as an encrypted ``.dwdataset``
payload under the research manifest directory. The plaintext SQLite database
is decrypted into memory and never written back to disk by this loader.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATASET_PACKAGE_SCHEMA = "decisioworks.research_dataset.v1"
MANIFEST_SCHEMA = "decisioworks.research_dataset_manifest.v1"


@dataclass(frozen=True)
class ResearchDatasetPayload:
    """Decrypted research dataset plus identity metadata."""

    plaintext: bytes
    dataset_id: str
    relative_path: str
    source_sha256: str
    encrypted_dataset_path: str
    encrypted_dataset_sha256: str
    manifest_path: str


def load_research_dataset_payload(
    db_file: str,
    *,
    source_reference: str = "",
    dataset_manifest_path: str = "",
) -> ResearchDatasetPayload | None:
    """Return decrypted dataset bytes when a research bundle matches.

    ``None`` means no research manifest was supplied or no matching encrypted
    payload is available, allowing the caller to continue with a normal SQLite
    path when appropriate.
    """

    if not dataset_manifest_path:
        return None

    manifest_path = Path(dataset_manifest_path).expanduser().resolve()
    if not manifest_path.exists():
        return None

    manifest = _load_manifest(manifest_path)
    reference = _normalize_dataset_reference(source_reference or db_file)
    if not reference:
        return None

    entry = _find_manifest_entry(manifest, reference)
    if entry is None:
        return None
    encrypted_rel = str(
        entry.get("encrypted_path")
        or entry.get("encrypted_relative_path")
        or ""
    ).strip()
    if not encrypted_rel:
        raise RuntimeError(
            f"research dataset has no encrypted payload path: {reference}"
        )

    encrypted_path = (manifest_path.parent / encrypted_rel).resolve()
    if not encrypted_path.exists() or not encrypted_path.is_file():
        raise RuntimeError(
            f"research dataset payload is not readable: {encrypted_path}"
        )

    encrypted_sha256 = _sha256_file(encrypted_path)
    expected_encrypted_sha256 = _normalize_hash(
        entry.get("encrypted_sha256") or entry.get("ciphertext_sha256")
    )
    if expected_encrypted_sha256 and encrypted_sha256 != expected_encrypted_sha256:
        raise RuntimeError("research dataset encrypted payload hash mismatch")

    envelope = json.loads(encrypted_path.read_text(encoding="utf-8"))
    plaintext = _decrypt_dataset_with_gock(envelope, reference)
    plaintext_sha256 = _sha256_bytes(plaintext)
    expected_plaintext_sha256 = _normalize_hash(
        entry.get("sha256")
        or entry.get("hash")
        or entry.get("data_db_sha256")
    )
    if plaintext_sha256 != expected_plaintext_sha256:
        raise RuntimeError("research dataset plaintext hash mismatch")

    return ResearchDatasetPayload(
        plaintext=plaintext,
        dataset_id=str(entry.get("dataset_id") or Path(reference).parent.name),
        relative_path=reference,
        source_sha256=plaintext_sha256,
        encrypted_dataset_path=str(encrypted_path),
        encrypted_dataset_sha256=encrypted_sha256,
        manifest_path=str(manifest_path),
    )


def sqlite_memory_connection(payload: bytes) -> sqlite3.Connection:
    """Create an in-memory SQLite connection from database bytes."""

    connection = sqlite3.connect(":memory:")
    deserialize = getattr(connection, "deserialize", None)
    if deserialize is None:
        connection.close()
        raise RuntimeError(
            "current Python sqlite3 build does not support in-memory deserialize"
        )
    deserialize(payload)
    return connection


def _load_manifest(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError("research dataset manifest must be a JSON object")
    schema = str(value.get("schema") or MANIFEST_SCHEMA)
    if schema != MANIFEST_SCHEMA:
        raise RuntimeError(f"unsupported research dataset manifest schema: {schema}")
    return value


def _find_manifest_entry(
    manifest: dict[str, Any],
    reference: str,
) -> dict[str, Any] | None:
    for item in manifest.get("datasets", []) or []:
        if not isinstance(item, dict):
            continue
        item_reference = _normalize_dataset_reference(
            item.get("relative_path")
            or item.get("path")
            or item.get("source")
        )
        if item_reference == reference:
            return item
    return None


def _decrypt_dataset_with_gock(
    envelope: dict[str, Any],
    relative_path: str,
) -> bytes:
    """Delegate research payload decryption to GOCK's verified rkey gate."""

    try:
        import OptimizationCalculusKernel as gock  # type: ignore
        decrypt = getattr(gock, "decrypt_research_dataset_payload")
        plaintext = decrypt(envelope, relative_path)
    except Exception as exc:
        raise RuntimeError(
            f"research dataset requires GOCK license verification support: {exc}"
        ) from exc
    if not isinstance(plaintext, (bytes, bytearray)):
        raise RuntimeError("GOCK research dataset decryptor returned non-bytes data")
    return bytes(plaintext)


def _normalize_dataset_reference(value: Any) -> str:
    text = str(value or "").strip().replace("\\", "/")
    if not text:
        return ""
    marker = "DataSets/"
    if marker in text:
        text = text[text.index(marker):]
    return "/".join(part for part in text.split("/") if part not in {"", "."})


def _normalize_hash(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text.startswith("sha256:"):
        text = text.split(":", 1)[1]
    return text


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()
