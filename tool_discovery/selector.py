"""Select a small relevant tool set for the current user request."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .catalog import ToolCatalog
from .index import ToolIndex, query_tokens
from .manifest import ToolManifest


_RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
_PERMISSION_ORDER = {"safe": 0, "confirm": 1, "dangerous": 2, "blocked": 3}

_DEFAULT_INTERNAL_IDS = ("gateway", "llm.local")

_TASK_HINTS: dict[str, set[str]] = {
    "filesystem": {
        "file",
        "files",
        "path",
        "read",
        "write",
        "list",
        "ls",
        "dir",
        "directory",
        "folder",
        "delete",
        "remove",
        "exists",
        "mkdir",
        "создай",
        "создать",
        "файл",
        "файла",
        "файлы",
        "файлов",
        "файлу",
        "папка",
        "папке",
        "папку",
        "директория",
        "директории",
        "список",
        "удали",
        "удалить",
        "прочитай",
        "запиши",
        "сохрани",
        "содержимое",
        "код",
        "коде",
        "ошибка",
        "ошибку",
        "test",
        "tests",
        "тест",
        "тесты",
    },
    "editor": {"edit", "patch", "replace", "исправь", "измени", "код", "коде", "bug", "ошибка", "ошибку"},
    "shell": {"test", "tests", "run", "pytest", "unittest", "pip", "command", "terminal", "запусти", "тест", "тесты"},
    "gateway": {"session", "context", "recovery", "policy", "контекст", "сессия"},
    "telegram.connector": {"telegram", "chat", "message", "send", "bot", "телеграм"},
    "llm.local": {"model", "generate", "llm", "image", "video"},
    "web.search": {
        "search",
        "google",
        "news",
        "weather",
        "forecast",
        "online",
        "internet",
        "website",
        "lookup",
        "browse",
        "wikipedia",
        "поиск",
        "найди",
        "найти",
        "погода",
        "погоду",
        "новости",
        "новость",
        "прогноз",
        "курс",
        "интернет",
        "гугл",
        "загугли",
    },
}


@dataclass(frozen=True)
class SelectionOptions:
    top_k: int = 8
    min_score: float = 0.0
    capability_type: str = "tool"
    enabled_only: bool = True
    include_ids: tuple[str, ...] = ()
    exclude_ids: tuple[str, ...] = _DEFAULT_INTERNAL_IDS
    max_risk: str = "critical"
    max_permission: str = "dangerous"
    prefer_safe: bool = True


@dataclass(frozen=True)
class SelectionResult:
    manifest: ToolManifest
    score: float
    reasons: tuple[str, ...] = field(default_factory=tuple)


class ToolSelector:
    """Lexical, deterministic top-K selector over capability manifests."""

    def __init__(self, catalog: ToolCatalog) -> None:
        self.catalog = catalog
        self.index = ToolIndex(catalog.all())

    def select(self, query: str, options: SelectionOptions | None = None) -> list[ToolManifest]:
        return [result.manifest for result in self.rank(query, options)]

    def rank(self, query: str, options: SelectionOptions | None = None) -> list[SelectionResult]:
        options = options or SelectionOptions()
        query_set = query_tokens(query)
        results: list[SelectionResult] = []
        for manifest in self.catalog.all():
            if not _allowed(manifest, options):
                continue
            score, reasons = self._score_manifest(query, query_set, manifest, options)
            if manifest.id in options.include_ids:
                score += 100.0
                reasons.append("explicit include")
            if score < options.min_score and manifest.id not in options.include_ids:
                continue
            results.append(SelectionResult(manifest, score, tuple(reasons)))
        results.sort(key=lambda result: (-result.score, _risk_value(result.manifest), result.manifest.id))
        return results[: max(0, options.top_k)]

    def _score_manifest(
        self,
        query: str,
        query_set: set[str],
        manifest: ToolManifest,
        options: SelectionOptions,
    ) -> tuple[float, list[str]]:
        reasons: list[str] = []
        score = self.index.score(query, manifest)
        if score > 0:
            reasons.append("keyword match")

        tag_hits = query_set.intersection({tag.lower() for tag in manifest.tags})
        if tag_hits:
            score += 4.0 * len(tag_hits)
            reasons.append("tag match")

        op_hits = query_set.intersection({op.lower() for op in manifest.operations})
        if op_hits:
            score += 3.0 * len(op_hits)
            reasons.append("operation match")

        field_hits = query_set.intersection({field.lower() for field in manifest.input_fields})
        if field_hits:
            score += 1.5 * len(field_hits)
            reasons.append("schema field match")

        hinted = _TASK_HINTS.get(manifest.id, set()).intersection(query_set)
        if hinted:
            score += 6.0 + len(hinted)
            reasons.append("task hint")

        if manifest.capability_type == options.capability_type:
            score += 0.5

        if options.prefer_safe:
            score -= _risk_value(manifest) * 0.5
            score -= _permission_value(manifest) * 0.35

        return score, reasons


def _allowed(manifest: ToolManifest, options: SelectionOptions) -> bool:
    if manifest.id in options.exclude_ids and manifest.id not in options.include_ids:
        return False
    if options.enabled_only and not manifest.enabled:
        return False
    if options.capability_type and manifest.capability_type != options.capability_type:
        return False
    if _risk_value(manifest) > _RISK_ORDER.get(options.max_risk, 3):
        return False
    if _permission_value(manifest) > _PERMISSION_ORDER.get(options.max_permission, 3):
        return False
    return True


def _risk_value(manifest: ToolManifest) -> int:
    return _RISK_ORDER.get(manifest.risk_level, 0)


def _permission_value(manifest: ToolManifest) -> int:
    return _PERMISSION_ORDER.get(manifest.permission_level, 0)
