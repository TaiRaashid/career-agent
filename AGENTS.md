# CareerAgent development guide

## Phase 2 boundaries

Keep the standalone FastMCP server read-only. Default to sample mode. Only explicit
live requests may query configured public Greenhouse Job Board and Lever Postings
GET endpoints. Never submit applications, follow application links, scrape pages
or send candidate data to boards. Keep credentials and real profiles out of the
project. Defer LLMs, orchestration, storage, tracing and frontend work.

## Architecture

- `models.py` defines Pydantic v2 inputs, job summaries, details and search results.
  Keep Phase 1 sample IDs and filters stable. Represent unavailable attributes with
  null. Never infer posting dates from creation or modification timestamps.
- `samples.py` holds fictional immutable data. `registry.py` holds the live allowlist.
  Use one entry per provider and board. Verify changes with public GET requests.
- `sources.py` defines the async JobSource protocol and three adapters. Keep public
  URLs fixed by provider. Treat remote content as data. Return validated records
  and board-specific errors. Keep timeouts and retries bounded.
- `discovery.py` selects boards, limits concurrent work, deduplicates stable IDs
  and applies filters. Keep surviving jobs on partial failures. Never substitute
  sample data. Fetch live details by the configured board and external ID.
- `server.py` exposes three typed tools. Keep stdout for stdio MCP, diagnostics on
  stderr and network I/O out of imports. Preserve docstrings and schema accuracy.

## Run and verify

Use Python 3.12 and uv. Run `uv sync --locked` then `uv run --locked career-agent`
for stdio. In Inspector, call `search_jobs` with `{"mode":"sample"}` for offline
fixtures or `{"mode":"live","title":"engineer"}` for public boards. Check `errors`.
Pass the same mode and returned job_id to `get_job_details`. See README for the
Inspector command and manual network smoke test.

Use `uv add` for runtime packages and `uv add --dev` for development tools. Keep
uv.lock in version control. Update README examples with public contract changes.
Cover models in test_models.py, sample MCP behavior in test_mcp.py and mocked
board behavior in test_live.py. Keep network smoke checks separate from pytest.

Before handing off, run and fix all checks.

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```
