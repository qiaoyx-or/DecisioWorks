# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Business-property names mapped to standardized data fields."""

from __future__ import annotations

from typing import Any


def build_property_mappings(
    property_fields: list[Any],
    mappings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate business-property mappings against loaded property fields."""

    available = list(property_fields or [])
    result: dict[str, Any] = {}
    normalized_names: dict[str, str] = {}

    for raw_name, selector in dict(mappings or {}).items():
        name = str(raw_name).strip()
        if not name:
            raise ValueError("business property name is required")
        normalized_name = name.casefold()
        if normalized_name in normalized_names:
            raise ValueError(f"duplicate business property name: {name}")

        field = _resolve_field_selector(available, selector)
        result[name] = field
        normalized_names[normalized_name] = name

    return result


def resolve_property_field(data: Any, property_name: str) -> tuple[int, Any]:
    """Resolve a business-facing property name to GOCK's field index."""

    name = str(property_name).strip()
    mappings = dict(getattr(data, "property_mappings", {}) or {})
    matched = [
        field for mapped_name, field in mappings.items()
        if str(mapped_name).casefold() == name.casefold()
    ]
    if not matched:
        available = ", ".join(sorted(map(str, mappings))) or "<none>"
        raise KeyError(
            f"unknown business property {name!r}; "
            f"define it in data_acquisition.property_mappings. "
            f"Available properties: {available}"
        )
    if len(matched) > 1:
        raise ValueError(f"ambiguous business property mapping: {name}")

    field = matched[0]
    try:
        return list(data.property_fields).index(field), field
    except ValueError as exc:
        raise ValueError(
            f"mapped field {field!r} for business property {name!r} "
            "is not present in property_fields"
        ) from exc


def _resolve_field_selector(property_fields: list[Any], selector: Any) -> Any:
    if isinstance(selector, (list, tuple)) and len(selector) == 2:
        candidate = tuple(selector)
        if candidate in property_fields:
            return candidate

    text = str(selector).strip()
    table_matches = [
        field for field in property_fields
        if isinstance(field, tuple) and str(field[0]) == text
    ]
    if len(table_matches) == 1:
        return table_matches[0]

    if "." in text:
        table, field_name = text.split(".", 1)
        candidate = (table, field_name)
        if candidate in property_fields:
            return candidate

    available = ", ".join(map(str, property_fields)) or "<none>"
    raise ValueError(
        f"property mapping selector {selector!r} does not match a loaded "
        f"property field. Available fields: {available}"
    )
