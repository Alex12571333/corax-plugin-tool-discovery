"""Typed extension manifest catalog scanning."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .manifest import ToolManifest, load_manifest


_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
}


class ToolCatalog:
    """In-memory catalog of normalized tool manifests."""

    def __init__(self, manifests: Iterable[ToolManifest] = ()) -> None:
        self._manifests = list(manifests)
        self._by_id = {manifest.id: manifest for manifest in self._manifests}

    @classmethod
    def from_roots(cls, roots: Iterable[str | Path]) -> "ToolCatalog":
        return cls(discover_manifests(roots))

    def __len__(self) -> int:
        return len(self._manifests)

    def __iter__(self):
        return iter(self._manifests)

    def all(self) -> list[ToolManifest]:
        return list(self._manifests)

    def enabled(self) -> list[ToolManifest]:
        return [manifest for manifest in self._manifests if manifest.enabled]

    def get(self, cap_id: str) -> ToolManifest | None:
        return self._by_id.get(cap_id)


def discover_manifests(roots: Iterable[str | Path]) -> list[ToolManifest]:
    manifests: list[ToolManifest] = []
    seen_paths: set[Path] = set()
    for root_value in roots:
        root = Path(root_value).expanduser()
        for manifest_path in _manifest_paths(root):
            resolved = manifest_path.resolve()
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            try:
                manifests.append(load_manifest(manifest_path))
            except (OSError, ValueError):
                continue
    manifests.sort(key=lambda manifest: manifest.id)
    return manifests


def _manifest_paths(root: Path) -> Iterable[Path]:
    if root.is_file() and root.name in {"extension.json", "capability.json"}:
        yield root
        return
    if (root / "extension.json").is_file():
        yield root / "extension.json"
        return
    if (root / "capability.json").is_file():
        yield root / "capability.json"
        return
    if not root.is_dir():
        return
    canonical_roots: set[Path] = set()
    for path in root.rglob("extension.json"):
        if not _is_skipped(path):
            canonical_roots.add(path.parent.resolve())
            yield path
    for path in root.rglob("capability.json"):
        if not _is_skipped(path) and path.parent.resolve() not in canonical_roots:
            yield path


def _is_skipped(path: Path) -> bool:
    return any(part in _SKIP_DIRS or part.startswith(".") for part in path.parts)
