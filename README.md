# Corax Tool Discovery Plugin

Manifest-only tool discovery and top-K selection for Corax.

This repository is an SDK/runtime helper library, not a loadable extension. It
has no `extension.json` because it provides discovery infrastructure to the
host rather than a runtime component.

This package solves a core agent scaling problem: the LLM should not see every installed tool at once. It should see only the tools that are relevant to the current user request.

## Flow

```text
User message
  -> ToolCatalog scans extension.json files
  -> ToolSelector ranks relevant enabled tools
  -> prompt.llm_tool_specs returns only top-K tool specs
  -> LLM plans with a compact tool set
  -> Core loads and executes selected tools later
```

The selector never imports extension code and never reads secrets. It prefers
`extension.json`, accepts legacy `capability.json` during migration, and
hard-filters every kind except `tool`.

## Package Layout

```text
tool_discovery/
├── catalog.py
├── selector.py
├── index.py
├── manifest.py
└── prompt.py
```

## Example

```python
from tool_discovery import SelectionOptions, ToolCatalog, ToolSelector, llm_tool_specs

catalog = ToolCatalog.from_roots([
    "../corax-filesystem-capability",
    "../corax-editor-capability",
    "../corax-shell-capability",
])

selector = ToolSelector(catalog)
tools = selector.select(
    "исправь ошибку в коде и запусти тесты",
    SelectionOptions(top_k=8),
)

specs = llm_tool_specs(tools)
```

Expected selected tools include `filesystem`, `editor`, and `shell`, not unrelated connectors.

## Tests

```bash
python -m unittest discover -s tests -v
```
