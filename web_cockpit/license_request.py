# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Customer-side hardware collection for issuer-compatible license requests.

This module intentionally contains no signing key and no license issuing logic.
Raw stable hardware identifiers are hashed before they enter the request.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import platform
import socket
import uuid
from pathlib import Path
from typing import Any


REQUEST_SCHEMA_VERSION = "gock-license-request-v1"
PUBLIC_PRODUCT_NAME = "DecisioWorks"
PUBLIC_PRODUCT_VERSION = "v1.4.0"
LICENSE_ROLES = ("trial", "research", "personal", "education", "enterprise")
LICENSE_LEVELS = ("basic", "professional", "enterprise", "platform")
LEVEL_MODULES = {
    "basic": ("workshop",),
    "professional": ("circular_sequence", "marginalization", "workshop"),
    "enterprise": (
        "agent_api",
        "circular_sequence",
        "enterprise_dispatch",
        "marginalization",
        "workshop",
    ),
    "platform": (
        "agent_api",
        "circular_sequence",
        "enterprise_dispatch",
        "marginalization",
        "workshop",
    ),
}


def request_options() -> dict[str, Any]:
    """Return public form options without exposing issuer-side tooling."""

    return {
        "schema": REQUEST_SCHEMA_VERSION,
        "roles": list(LICENSE_ROLES),
        "levels": list(LICENSE_LEVELS),
        "default": {
            "organization_type": "",
            "organization_name": "",
            "contact": "",
            "role": "enterprise",
            "level": "professional",
            "valid_days": 365,
            "valid_until": "",
            "product_name": PUBLIC_PRODUCT_NAME,
            "product_version": PUBLIC_PRODUCT_VERSION,
            "notes": "",
        },
        "privacy": (
            "Stable machine, DMI, disk, MAC and CPU identifiers are hashed "
            "before being written to the request file."
        ),
    }


def collect_hardware_info() -> dict[str, Any]:
    """Collect the same hashed hardware fields expected by the issuer."""

    hostname = platform.node() or socket.gethostname()
    mac_value = f"{uuid.getnode():012x}"
    machine_ids = _collect_hashed_files([
        "/etc/machine-id",
        "/var/lib/dbus/machine-id",
    ])
    dmi_ids = _collect_hashed_files([
        "/sys/class/dmi/id/product_uuid",
        "/sys/class/dmi/id/product_serial",
        "/sys/class/dmi/id/board_serial",
        "/sys/class/dmi/id/chassis_serial",
    ])
    disk_ids = _collect_disk_identifiers()
    cpu_model = _linux_cpu_model() or platform.processor() or platform.machine()
    stable_identifiers = {
        "hostname_sha256": _sha256_text(hostname),
        "mac_sha256": _sha256_text(mac_value),
        "machine_ids": machine_ids,
        "dmi_ids": dmi_ids,
        "disk_ids": disk_ids,
        "system": platform.system(),
        "machine": platform.machine(),
        "processor_sha256": _sha256_text(cpu_model),
    }
    warnings: list[str] = []
    if not machine_ids:
        warnings.append("No Linux machine-id identifiers were readable.")
    if not dmi_ids:
        warnings.append("No DMI serial identifiers were readable.")
    if not disk_ids:
        warnings.append("No stable disk identifiers were readable.")

    return {
        "binding": {
            "hardware_fingerprint": _sha256_json(stable_identifiers),
            "fingerprint_algorithm": "sha256(canonical-json:hashed-stable-identifiers)",
            "sensitive_identifiers": "hashed-only",
            "stable_identifiers": stable_identifiers,
        },
        "host": {
            "hostname": hostname,
            "fqdn": socket.getfqdn(),
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": cpu_model,
            "python_version": platform.python_version(),
        },
        "warnings": warnings,
    }


def build_license_request(
    options: dict[str, Any] | None = None,
    *,
    now: dt.datetime | None = None,
    hardware: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a request accepted by the issuer-side license generator."""

    values = dict(options or {})
    current = _as_utc(now or dt.datetime.now(dt.timezone.utc))
    valid_from = _parse_datetime(values.get("valid_from")) if values.get("valid_from") else current
    valid_days = _bounded_int(values.get("valid_days"), 365, 1, 3650)
    valid_until = (
        _parse_datetime(values.get("valid_until"))
        if values.get("valid_until")
        else valid_from + dt.timedelta(days=valid_days)
    )
    if valid_until <= valid_from:
        raise ValueError("valid_until must be later than valid_from")
    valid_days = max(1, int((valid_until - valid_from).total_seconds() // 86400))

    role = _choice(values.get("role"), LICENSE_ROLES, "enterprise", "role")
    level = _choice(values.get("level"), LICENSE_LEVELS, "professional", "level")
    organization_type = _limited_text(values.get("organization_type"), 80)
    organization_name = _limited_text(values.get("organization_name"), 200)
    contact = _limited_text(values.get("contact"), 200)
    product_name = _limited_text(
        values.get("product_name") or PUBLIC_PRODUCT_NAME,
        120,
    )
    product_version = _limited_text(values.get("product_version") or PUBLIC_PRODUCT_VERSION, 80)
    notes = _limited_text(values.get("notes"), 1000)
    hardware_info = hardware or collect_hardware_info()
    fingerprint = hardware_info["binding"]["hardware_fingerprint"]
    request_seed = {
        "generated_at": _isoformat(current),
        "organization_name": organization_name,
        "level": level,
        "hardware_fingerprint": fingerprint,
    }
    request_id = (
        f"REQ-{current.strftime('%Y%m%d')}-"
        f"{_sha256_json(request_seed)[:10].upper()}"
    )
    payload: dict[str, Any] = {
        "schema": REQUEST_SCHEMA_VERSION,
        "request_id": request_id,
        "generated_at": _isoformat(current),
        "generated_at_epoch": int(current.timestamp()),
        "organization": {
            "type": organization_type,
            "name": organization_name,
            "contact": contact,
        },
        "product": {
            "name": product_name,
            "version": product_version,
        },
        "authorization": {
            "role": role,
            "level": level,
            "modules": list(LEVEL_MODULES[level]),
            "valid_from": _isoformat(valid_from),
            "valid_until": _isoformat(valid_until),
            "valid_from_epoch": int(valid_from.timestamp()),
            "valid_until_epoch": int(valid_until.timestamp()),
            "valid_days": valid_days,
        },
        "hardware": hardware_info,
        "assets": {
            "request_purpose": "license_generation",
            "tool": "web_cockpit.license_request",
            "format_version": 1,
        },
        "collection_schema": collection_schema(),
        "notes": notes,
    }
    payload["request_fingerprint"] = _sha256_json(payload)
    return payload


def collection_schema() -> dict[str, Any]:
    """Describe collected fields so the requester can review the file."""

    return {
        "version": 1,
        "required": [
            _field(
                "hardware.binding.hardware_fingerprint",
                "hardware_binding",
                "Primary device fingerprint derived from hashed stable identifiers.",
                "sha256",
            ),
            _field(
                "hardware.binding.stable_identifiers",
                "hardware_binding",
                "Hashed machine-id, DMI, disk, MAC and CPU identifiers.",
                "sha256",
            ),
            _field(
                "authorization.level / authorization.valid_until",
                "authorization",
                "Requested license level and time window; issuer may override them.",
            ),
            _field(
                "product.name / product.version",
                "product",
                "Requested DecisioWorks product identity and version.",
            ),
        ],
        "optional": [
            _field(
                "organization",
                "customer",
                "Optional organization name, type and contact information.",
            ),
            _field(
                "hardware.host / hardware.platform",
                "diagnostic",
                "Host labels and platform information used for compatibility support.",
            ),
            _field("notes", "customer", "Optional notes sent to the issuer."),
        ],
        "privacy": (
            "Raw disk, DMI, machine-id, MAC and CPU identifiers are not stored. "
            "The downloaded request should still be reviewed before it is sent."
        ),
    }


def _field(path: str, category: str, description: str, storage: str = "plain") -> dict[str, str]:
    return {
        "path": path,
        "category": category,
        "storage": storage,
        "description": description,
    }


def _collect_hashed_files(paths: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in paths:
        value = _read_stable_identifier(Path(item))
        if value:
            result[item] = _sha256_text(value)
    return result


def _collect_disk_identifiers() -> dict[str, str]:
    identifiers: dict[str, str] = {}
    by_id = Path("/dev/disk/by-id")
    if by_id.exists():
        try:
            values = sorted(
                path.name
                for path in by_id.iterdir()
                if path.name and not path.name.startswith(".")
            )
        except OSError:
            values = []
        if values:
            identifiers["/dev/disk/by-id"] = _sha256_text("\n".join(values))

    sys_block = Path("/sys/block")
    if sys_block.exists():
        for block in sorted(sys_block.iterdir()):
            if block.name.startswith(("loop", "ram", "fd")):
                continue
            for relative in ("device/serial", "device/wwid", "wwid"):
                value = _read_stable_identifier(block / relative)
                if value:
                    identifiers[f"/sys/block/{block.name}/{relative}"] = _sha256_text(value)
    return identifiers


def _read_stable_identifier(path: Path) -> str | None:
    try:
        value = path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return None
    invalid = {"none", "unknown", "not specified", "to be filled by o.e.m."}
    return value if value and value.lower() not in invalid else None


def _linux_cpu_model() -> str | None:
    try:
        lines = Path("/proc/cpuinfo").read_text(
            encoding="utf-8",
            errors="ignore",
        ).splitlines()
    except OSError:
        return None
    for line in lines:
        if line.lower().startswith("model name"):
            return line.split(":", 1)[1].strip()
    return None


def _parse_datetime(value: Any) -> dt.datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError("datetime value must not be empty")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _as_utc(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).replace(microsecond=0)


def _isoformat(value: dt.datetime) -> str:
    return _as_utc(value).isoformat().replace("+00:00", "Z")


def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _choice(value: Any, choices: tuple[str, ...], default: str, field: str) -> str:
    selected = str(value or default).strip().lower()
    if selected not in choices:
        raise ValueError(f"unsupported {field}: {selected}")
    return selected


def _limited_text(value: Any, maximum: int) -> str:
    text = str(value or "").strip()
    if len(text) > maximum:
        raise ValueError(f"text field exceeds {maximum} characters")
    return text


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_json(value: Any) -> str:
    data = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()
