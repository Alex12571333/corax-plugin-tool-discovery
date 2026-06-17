# Corax Tool Discovery Plugin

Manifest-only tool discovery and top-K capability selection for Corax.

This package solves a core agent scaling problem: the LLM should not see every installed tool at once. It should see only the tools that are relevant to the current user request.

## Flow

```text
User message
  -> ToolCatalog scans capability.json files
  -> ToolSelector ranks relevant enabled tools
  -> prompt.llm_tool_specs returns only top-K tool specs
  -> LLM plans with a compact tool set
  -> Core loads and executes selected capabilities later
```

The selector never imports capability code and never reads secrets. It reads only `capability.json`.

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
