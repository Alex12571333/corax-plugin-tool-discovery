from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tool_discovery import (
    SelectionOptions,
    ToolCatalog,
    ToolSelector,
    compact_tool_list,
    llm_tool_specs,
    load_manifest,
)


def write_manifest(
    root: Path,
    name: str,
    data: dict,
    *,
    filename: str = "capability.json",
) -> Path:
    path = root / name
    path.mkdir()
    (path / filename).write_text(json.dumps(data), encoding="utf-8")
    (path / "main.py").write_text("raise RuntimeError('must not load')\n", encoding="utf-8")
    return path


def manifest(cap_id: str, **overrides) -> dict:
    data = {
        "id": cap_id,
        "name": cap_id.title(),
        "description": f"{cap_id} capability",
        "version": "1.0.0",
        "tags": [cap_id],
        "permission_level": "safe",
        "risk_level": "low",
        "side_effects": [],
        "input_schema": {"type": "object", "properties": {}},
        "output_schema": {"type": "object"},
        "entrypoint": "main:Capability",
        "capability_type": "tool",
    }
    data.update(overrides)
    return data


class ToolDiscoveryTests(unittest.TestCase):
    def test_load_manifest_normalizes_fields_without_loading_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool_root = write_manifest(root, "filesystem", manifest("filesystem", tags=["files", "workspace"]))

            loaded = load_manifest(tool_root)

            self.assertEqual(loaded.id, "filesystem")
            self.assertEqual(loaded.tags, ("files", "workspace"))
            self.assertEqual(loaded.capability_type, "tool")

    def test_catalog_discovers_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(root, "filesystem", manifest("filesystem"))
            write_manifest(root, "shell", manifest("shell", permission_level="dangerous", risk_level="high"))

            catalog = ToolCatalog.from_roots([root])

            self.assertEqual(len(catalog), 2)
            self.assertIsNotNone(catalog.get("shell"))

    def test_loads_canonical_extension_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool_root = write_manifest(
                root,
                "filesystem",
                {
                    "id": "filesystem",
                    "name": "Filesystem",
                    "kind": "tool",
                    "security": {
                        "permission_level": "confirm",
                        "risk_level": "medium",
                        "side_effects": ["write_file"],
                    },
                    "schemas": {
                        "input": {"type": "object", "properties": {"path": {}}},
                        "output": {"type": "object"},
                    },
                },
                filename="extension.json",
            )
            loaded = load_manifest(tool_root)
            self.assertEqual(loaded.kind, "tool")
            self.assertEqual(loaded.input_fields, ("path",))

    def test_selector_prefers_code_tools_for_code_and_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(
                root,
                "filesystem",
                manifest(
                    "filesystem",
                    description="Read and write workspace files",
                    tags=["files", "workspace"],
                    input_schema={"type": "object", "properties": {"operation": {"enum": ["read", "write"]}, "path": {"type": "string"}}},
                ),
            )
            write_manifest(
                root,
                "editor",
                manifest("editor", description="Edit and patch source code", tags=["code", "edit"]),
            )
            write_manifest(
                root,
                "shell",
                manifest("shell", description="Run tests and shell commands", tags=["test", "shell"], permission_level="dangerous", risk_level="high"),
            )
            write_manifest(
                root,
                "telegram.connector",
                manifest("telegram.connector", description="Telegram chat transport", tags=["telegram", "chat"], capability_type="connector"),
            )

            selector = ToolSelector(ToolCatalog.from_roots([root]))
            selected = selector.select("исправь ошибку в коде и запусти тесты", SelectionOptions(top_k=8))
            ids = [tool.id for tool in selected]

            self.assertIn("filesystem", ids)
            self.assertIn("editor", ids)
            self.assertIn("shell", ids)
            self.assertNotIn("telegram.connector", ids)

    def test_low_risk_tool_is_not_sole_survivor_on_file_query(self) -> None:
        # Regression: prefer_safe pushed medium-risk filesystem below 0 on an
        # unrecognised file phrasing while a low-risk web.search survived on the
        # constant capability-type bonus alone, becoming the only selected tool.
        # A min_score above that floor excludes zero-relevance tools, and the
        # web.search/filesystem task hints route file vs web intents correctly.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(
                root,
                "filesystem",
                manifest(
                    "filesystem",
                    description="Read, write, and manage workspace files",
                    tags=["files", "workspace"],
                    permission_level="confirm",
                    risk_level="medium",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "operation": {"enum": ["list", "delete"]},
                            "path": {"type": "string"},
                        },
                    },
                ),
            )
            write_manifest(
                root,
                "web.search",
                manifest(
                    "web.search",
                    description="Search the web via SearXNG and return results",
                    tags=["web", "search"],
                    permission_level="confirm",
                    risk_level="low",
                ),
            )
            selector = ToolSelector(ToolCatalog.from_roots([root]))
            options = SelectionOptions(top_k=8, min_score=1.0)

            file_ids = [tool.id for tool in selector.select("покажи список файлов в папке", options)]
            self.assertIn("filesystem", file_ids)
            self.assertNotEqual(file_ids, ["web.search"])

            web_ids = [tool.id for tool in selector.select("найди свежие новости", options)]
            self.assertIn("web.search", web_ids)
            self.assertNotIn("filesystem", web_ids)

    def test_selector_hides_runtime_extensions_by_kind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(
                root,
                "gateway",
                manifest(
                    "gateway",
                    tags=["gateway", "policy"],
                    capability_type="service",
                ),
            )
            write_manifest(root, "filesystem", manifest("filesystem", tags=["files"]))

            selector = ToolSelector(ToolCatalog.from_roots([root]))
            selected = selector.select("gateway policy files", SelectionOptions(top_k=5))
            self.assertNotIn("gateway", [tool.id for tool in selected])

    def test_selector_filters_risk_and_permission(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(root, "filesystem", manifest("filesystem", tags=["files"]))
            write_manifest(root, "shell", manifest("shell", tags=["shell"], permission_level="dangerous", risk_level="high"))

            selector = ToolSelector(ToolCatalog.from_roots([root]))
            selected = selector.select(
                "run shell command",
                SelectionOptions(top_k=5, max_risk="medium", max_permission="confirm"),
            )

            self.assertEqual([tool.id for tool in selected], ["filesystem"])

    def test_prompt_helpers_return_compact_list_and_llm_specs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_manifest(
                root,
                "filesystem",
                manifest(
                    "filesystem",
                    description="Safely read and write files",
                    input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
                ),
            )
            tool = ToolCatalog.from_roots([root]).get("filesystem")
            assert tool is not None

            compact = compact_tool_list([tool])
            specs = llm_tool_specs([tool])

            self.assertIn("filesystem", compact)
            self.assertEqual(specs[0]["function"]["name"], "filesystem")
            self.assertIn("parameters", specs[0]["function"])


if __name__ == "__main__":
    unittest.main()
