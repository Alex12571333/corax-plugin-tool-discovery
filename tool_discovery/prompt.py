"""Compact LLM-facing tool summaries."""

from __future__ import annotations

import re
from typing import Iterable

from .manifest import ToolManifest


_SAFE_TOOL_NAME = re.compile(r"[^a-zA-Z0-9_-]")


def compact_tool_list(manifests: Iterable[ToolManifest], *, max_description: int = 120) -> str:
    lines = []
    for manifest in manifests:
        operations = f" ops={','.join(manifest.operations)}" if manifest.operations else ""
        tags = f" tags={','.join(manifest.tags[:5])}" if manifest.tags else ""
        risk = f" risk={manifest.risk_level}/{manifest.permission_level}"
        description = _compact(manifest.description, max_description)
        lines.append(f"- {manifest.id}: {description}{operations}{tags}{risk}")
    return "\n".join(lines)


def llm_tool_specs(manifests: Iterable[ToolManifest]) -> list[dict]:
    specs = []
    for manifest in manifests:
        specs.append(
            {
                "type": "function",
                "function": {
                    "name": _SAFE_TOOL_NAME.sub("_", manifest.id),
                    "description": manifest.description or manifest.name or manifest.id,
                    "parameters": manifest.input_schema or {"type": "object", "properties": {}},
                },
            }
        )
    return specs


def _compact(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}..."
