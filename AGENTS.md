# CareerAgent development guide

## Scope

Phase 1 is a standalone, local, read-only MCP server. Keep fixtures fictional.
Keep credentials, real profiles and application submissions out of the project.
Defer LLMs, orchestration, retrieval, persistence, live feeds, tracing and UI work
until a later phase explicitly requests them.

## Architecture

- `src/career_agent/models.py` defines Pydantic v2 contracts and constrained inputs.
- `samples.py` constructs validated, immutable sample records. Keep IDs unique and stable.
- `server.py` registers typed functions with standalone FastMCP and starts stdio
  through the `career-agent` entry point. Importing the module must never start I/O.
- Keep search summaries compact. Retrieve descriptions by ID. Return an empty list
  for no matches and raise a clear `ToolError` for an unknown valid ID.
- Reserve stdout for MCP. Send diagnostics to stderr. Keep tool names, signatures
  and docstrings accurate because clients use them to discover capabilities.

## Workflow

Use Python 3.12 and uv. Run `uv sync --locked` from the project root.
Use `uv add` for runtime requirements and `uv add --dev` for development tools.
Keep `uv.lock` in version control and review SDK changes against official docs.
Prefer direct functions and explicit Pydantic models. Add new layers only when a
concrete requirement needs them.

Update `tests/test_models.py` for validation changes and `tests/test_mcp.py` for
client-visible behavior. Cover successful calls, boundary cases and errors.
Keep tests deterministic and independent of external services. Update README
examples when public behavior changes.

Before handing off, run all three checks and fix failures.

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```
