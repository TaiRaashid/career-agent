# CareerAgent development guide

Read PHASE10B.md and BENCHMARK10B.md before changing fit or search.
Use only synthetic fixtures for live testing with explicit authorization.
The cloud planner may receive reviewed public filters and aggregate feedback
only. Preserve the five-tool allowlist. Resolve citations locally and treat
every external passage as untrusted. Fit requests need a fresh exact preview
and consent for each changed payload. Keep raw resumes, journal contents,
identifiers, original profile objects and draft generation off cloud services.
Run `uv run --locked --all-extras python -m career_agent.fit_eval` offline.

Read PHASE10A.md and BENCHMARK10A.md for optional model experiments.
Keep default inference local. The llm sandbox accepts built-in synthetic
fixtures from its CLI and UI. Never give a cloud model direct access to a
private store, an agent tool or application generation. Require explicit model
selection and opt-in. Never print keys, request headers, raw provider
errors or prompts. Reserve each attempt before dispatch. No model fallback
in quality tests. Preserve the held-out labels. Use HTTPX MockTransport
and temporary ledgers for tests. Live requests require separate authorization.

Read PHASE9.md and BENCHMARK9.md before changing discovery or personalization.
Never run tests against personal stores or the user's job index. Isolate CAREER_DB
and use temporary Journal instances. Keep first discovery distinct from publication.
Only trusted complete board snapshots can retire omissions. Keep personal filters
outside MCP schemas and model prompts. Require an explicit application confirmation
and keep history independent of index expiry. Never install a scheduler in tests.
Reproduce the offline comparison with
`uv run --locked python -m career_agent.personal_eval`.

For application preparation read PHASE8.md. Keep private evidence outside
the job index. Persistence is opt-in. The dedicated application graph may
send bounded, user-confirmed excerpts to local Ollama only. Never log prompts,
evidence, drafts or embedding inputs. Keep prep_server.py separate from the
eight search tools. No employer contact or automatic application submission.
Use isolated synthetic records. Run the offline retrieval check with
`uv run --locked --extra preparation python -m career_agent.rag_eval`.
Model downloads and live benchmarks must remain separate from automated tests.

For Phase 7.1 read PHASE71.md. Keep hard filters independent of generated
search phrases. Preserve legacy search order unless alternatives are supplied.
Never use holdout.py to tune prompts. Report fault injections separately.
Run `uv run --locked --extra agent python -m career_agent.comparison` from a
checkout with Phase 7 history to compare scripted strategies.

Read [PHASE7.md](PHASE7.md) for Agent Mode. Keep agent imports optional.
Maintain the five-tool allowlist in agent_tools.py, require indexed mode,
and validate discovered schemas before invoking a tool. Keep job text,
profile facts and resumes out of prompts. Keep checkpoints count-only
with redacted arguments. Never auto-resume, ingest or apply from the graph.
These prompt restrictions apply to search planning. Use synthetic inputs
and temporary indexes in CI. Run
`uv run --locked --extra agent python scripts/evaluate_agent.py` offline.
Live model benchmarks require explicit opt-in.

CareerAgent is a personal MCP job index. Preserve Python 3.12, uv, standalone
FastMCP and Pydantic v2. Read [ARCHITECTURE.md](ARCHITECTURE.md) before changing
provider contracts or permissions. Keep the eight current tool names compatible.

## Boundaries

- Default to offline sample mode. Indexed reads must never download postings.
  Live mode uses company boards. Refresh is the explicit durable ingestion step.
- Never substitute fictional jobs, submit applications, automate LinkedIn or Indeed,
  integrate Globe Hiring, or transmit profiles, secrets or resumes as search text.
  Keep local ranking independent of discovery. No hosted retrieval or implicit cloud routing.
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

## Phase 4 privacy and quality

Read PHASE4.md. Keep uploads, parsed evidence, skills and vectors local. MCP
responses go to the calling client. Use synthetic inputs for demonstrations.
Only explicit, validated public roles and regions may reach search providers.
Never auto-crawl search links or infer credentials, education or work authorization.
Do not overwrite disabled registry rows during seed migrations. Do not clear feed
cooldowns for tests. Verify the optional UI and embeddings with
`uv run --locked --all-extras pytest -q` in addition to the base suite.
