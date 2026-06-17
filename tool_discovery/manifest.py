"""Normalize capability manifests without loading capability code."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any


_TOKEN_RE = re.compile(r"[a-zA-Zа-яА-Я0-9_.:-]+")


@dataclass(frozen=True)
class ToolManifest:
    """A compact, safe view of a Corax capability manifest."""

    id: str
    name: str
    description: str
    version: str = ""
    tags: tuple[str, ...] = ()
    permission_level: str = "safe"
    risk_level: str = "low"
    side_effects: tuple[str, ...] = ()
    required_scopes: tuple[str, ...] = ()
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    entrypoint: str = ""
    capability_type: str = "tool"
    enabled: bool = True
    manifest_path: str = ""

    @property
    def operations(self) -> tuple[str, ...]:
        operation = self.input_schema.get("properties", {}).get("operation", {})
        values = operation.get("enum", [])
        if isinstance(values, list):
            return tuple(str(value) for value in values)
        return ()

    @property
    def input_fields(self) -> tuple[str, ...]:
        props = self.input_schema.get("properties", {})
        if isinstance(props, dict):
            return tuple(str(key) for key in props)
        return ()

    def tokens(self) -> set[str]:
        text = " ".join(
            [
                self.id,
                self.name,
                self.description,
                " ".join(self.tags),
                " ".join(self.operations),
                " ".join(self.input_fields),
                " ".join(self.side_effects),
                self.permission_level,
                self.risk_level,
                self.capability_type,
            ]
        )
        return {token.lower() for token in _TOKEN_RE.findall(text)}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "tags": list(self.tags),
            "permission_level": self.permission_level,
            "risk_level": self.risk_level,
            "side_effects": list(self.side_effects),
            "required_scopes": list(self.required_scopes),
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "entrypoint": self.entrypoint,
            "capability_type": self.capability_type,
            "enabled": self.enabled,
            "manifest_path": self.manifest_path,
            "operations": list(self.operations),
        }


def load_manifest(path: str | Path) -> ToolManifest:
    manifest_path = Path(path)
    if manifest_path.is_dir():
        manifest_path = manifest_path / "capability.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return normalize_manifest(data, manifest_path=manifest_path)


def normalize_manifest(data: dict[str, Any], *, manifest_path: str | Path = "") -> ToolManifest:
    if not isinstance(data, dict):
        raise ValueError("manifest must be an object")
    cap_id = _required_string(data, "id")
    name = _string(data.get("name")) or cap_id
    input_schema = data.get("input_schema") if isinstance(data.get("input_schema"), dict) else {}
    output_schema = data.get("output_schema") if isinstance(data.get("output_schema"), dict) else {}
    return ToolManifest(
        id=cap_id,
        name=name,
        description=_string(data.get("description")),
        version=_string(data.get("version")),
        tags=_string_tuple(data.get("tags")),
        permission_level=_string(data.get("permission_level"), "safe").lower(),
        risk_level=_string(data.get("risk_level"), "low").lower(),
        side_effects=_string_tuple(data.get("side_effects")),
        required_scopes=_string_tuple(data.get("required_scopes")),
        input_schema=input_schema,
        output_schema=output_schema,
        entrypoint=_string(data.get("entrypoint")),
        capability_type=_string(data.get("capability_type"), "tool").lower(),
        enabled=bool(data.get("enabled", True)),
        manifest_path=str(Path(manifest_path)) if manifest_path else "",
    )


def _required_string(data: dict[str, Any], key: str) -> str:
    value = _string(data.get(key))
    if not value:
        raise ValueError(f"manifest field {key!r} must be a non-empty string")
    return value


def _string(value: Any, default: str = "") -> str:
    if isinstance(value, str):
        return value.strip()
    return default


def _string_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())
