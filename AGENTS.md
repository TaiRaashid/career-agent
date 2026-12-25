# CareerAgent development guide

CareerAgent is a personal MCP job index. Preserve Python 3.12, uv, standalone
FastMCP and Pydantic v2. Read [ARCHITECTURE.md](ARCHITECTURE.md) before changing
provider contracts or permissions. Keep the six current tool names compatible.

## Boundaries

- Default to offline sample mode. Indexed reads must never download postings.
  Live mode uses company boards. Refresh is the explicit durable ingestion step.
- Never substitute fictional jobs, submit applications, automate LinkedIn or Indeed,
  integrate Globe Hiring, or transmit profiles, secrets or resumes as search text.
  Keep orchestration, AI ranking and RAG out of discovery.
- Use official documented APIs and provider attribution. Retain remote feed URLs,
  expiration checks and request cooldowns. Treat every remote field as untrusted.
- No arbitrary URL fetching. Page access requires operator review, exact URL
  approval, public DNS at connection time, robots permission and fixed budgets.
  Never work around access controls. Keep credentials, personal data, SQLite
  snapshots and environment files out of Git. Keep stdout for MCP.

## Workflows

Run from the repository root. Use `uv sync --locked` and `uv run --locked career-agent`.
Use `uv add` or `uv add --dev` for new dependencies. Review changes to uv.lock.
To check sample mode run `uv run --locked python scripts/smoke.py`.
For permitted network verification run `uv run --locked python scripts/index_smoke.py --refresh`.
Omit --refresh to test saved data offline. In Inspector use search_jobs with
`{"mode":"sample"}`, `{"mode":"indexed","query":"python"}` or
`{"mode":"live","company":"GitLab","title":"engineer"}`. See README for setup.

## Implementation

- Keep MCP glue in server.py and validated contracts in models.py. Preserve sample fixtures.
- Register adapters through sources.py or feeds.py. Keep ingestion independent of
  search. Store changes transactionally in storage.py. Migrate existing databases
  without re-enabling user-disabled sources. Registry seeds only initialize new data.
- Keep web discovery separate from permission to crawl. Keep authorized page
  parsing, transport safeguards and fixtures together in pages.py and test_pages.py.
- Mock all HTTP and isolate SQLite in tests. Update README and architecture when
  behavior changes. Run every check before handing off.

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```
