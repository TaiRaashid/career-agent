# Phase 7 | Local agent

This document records the original Phase 7 baseline. For current filters,
page budgets, hybrid planning and comparisons see [Phase 7.1](PHASE71.md).

## Windows setup

From the repository root in PowerShell, with uv and Ollama installed, run

```powershell
uv sync --locked --all-extras
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags
uv run --locked --all-extras streamlit run app.py
```

Open Agent Mode and choose Synthetic demo. Try "Find software engineer jobs
in India". The manual Matching tab remains available with only the ui extra.
To use an existing .env file, run

```powershell
uv run --locked --env-file .env --extra ui --extra agent streamlit run app.py
```

All variables below use the CAREER_AGENT_ prefix. See .env.example.

| Suffix | Default | Meaning |
|---|---|---|
| MODEL | qwen3.5:2b | Installed model tag |
| ENDPOINT | http://127.0.0.1:11434 | HTTP loopback only, no proxies or redirects |
| METHOD | schema | Constrained JSON, or native for a bound Action tool |
| TEMPERATURE | 0.1 | Sampling temperature |
| CONTEXT / OUTPUT | 4096 / 96 | Context and generation token limits |
| TIMEOUT | 35 | Seconds including waiting for the process-wide inference lock |
| MODELS / TOOLS / REFINEMENTS | 5 / 8 / 2 | Maximum calls and search expansions |
| SECONDS | 120 | Overall asyncio deadline, cleanup can take longer |
| HISTORY | agent-history.sqlite3 | Separate progress database, :memory: for temporary use |

Thinking is disabled. The health check lists installed models and rejects
cloud tags and remote hosts. Keep Ollama local and use trusted local weights.
There is no download, hosted provider, automatic application or background ingestion.

## How decisions work

See the [graph](ARCHITECTURE.md). LangChain ChatOllama selects one small
Pydantic Action containing a retrieval tool and query. Native mode binds
that single function. Schema mode uses Ollama JSON Schema and parses the
reply locally. Neither hands the model direct MCP access. A repeated or
invalid action, absent model or exhausted planning budget triggers ordinary
profile matching. Repeated identical tool calls stop before dispatch.

FastMCP starts under the current Python interpreter over stdio. The client
lists tools and checks the live input schemas plus the following permissions.

| Tool | Scope |
|---|---|
| process_resume | Only text supplied for this run, no agent-selected files |
| get_source_status | Local counts and health |
| search_jobs | Indexed only, up to 40 summaries per action |
| match_jobs | Existing ranking, optionally restricted to retrieved IDs |
| get_job_details | Indexed top result ID check |

The fictional sample profile, source management and refresh are unavailable
to the graph. Run ingestion separately only by explicit operator choice.
A reviewed profile skips parsing. The model sees up to 600 goal characters,
prior actions and counts. Never paste private details into the goal.
Descriptions are untrusted scorer inputs and never enter the planner.
All job fields and links come from typed indexed results.

Below three accepted results the graph can ask for another strategy. When
all keyword searches miss, a remaining tool slot permits one deterministic
profile pass. Results deduplicate by ID. The graph tracks returned match
IDs and pages submitted for scoring. Broad ranking reports aggregate
evaluation counts only. Progress events store run ID, node, tool, redacted
argument keys, timing, token totals when available, budgets and counts.
They omit goals, queries, raw text and profiles. Each committed row is a
progress checkpoint. An interrupted run can be inspected but cannot be
replayed from disk. Cancel signals the background task. Restart manually.

The filters cover India or worldwide evidence, explicit remote flags,
internships and early career title cues, backend, frontend, full-stack,
developer and a small set of technology terms. Named technologies are
combined with AND. Student priority uses title cues only. Recent priority
sorts by posting day within the bounded pool. Other wording, negation,
city restrictions and complex eligibility are unreliable. Use Matching
for finer filters. Verify student eligibility, authorization and job status
with the employer. A confirmed location does not establish permission to work.

## Reproduce measurements

```powershell
uv run --locked pytest -q -p no:cacheprovider
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
uv run --locked --extra agent python scripts/evaluate_agent.py
# Opt in to actual local inference with synthetic inputs
uv run --locked --extra agent python scripts/benchmark_agent.py
uv run --locked --extra agent python scripts/evaluate_agent.py --live
# Inspect the newest progress events
uv run --locked python -c "import sqlite3; print(sqlite3.connect('agent-history.sqlite3').execute('select event from events order by rowid desc limit 5').fetchall())"
```

On the i3-10100 with Qwen 3.5 2B Q8_0, five synthetic planning prompts
gave the following results after prompt tuning.

| Method | Valid | Expected tool | Mean seconds |
|---|---:|---:|---:|
| Native Action | 5/5 | 5/5 | 12.19 |
| Schema Action | 5/5 | 3/5 | 4.60 |

Both initially selected the expected tool only 3/5 times. The first native
call took 23.47 seconds. The revised benchmark was warm. The small sample
does not establish reliability. Schema is the latency-oriented default.
Use $env:CAREER_AGENT_METHOD='native' to compare. No generated tool call
is executed without validation.

The ten cases in agent_eval.py use isolated SQLite, six synthetic postings,
one refinement and actual in-process MCP handlers. Live mode uses Ollama for
eight cases and deliberately injects two faults. Selection measures the
first executed retrieval tool against the expected one. Completion requires
the exact fixture ID set and a completed graph, including a refinement in
the scarce case. Unknown eligibility expects no results. Claim checks compare
IDs, employers, titles and links. Malformed planner output counts against
validity before MCP argument validation.

| Metric | Scripted | Live plus two injected faults |
|---|---:|---:|
| Valid actions | 16/17 | 16/17 |
| First retrieval correct | 10/10 | 10/10 |
| Completed | 10/10 | 10/10 |
| Invalid MCP argument rate | 0% | 0% |
| Unsupported records | 0 | 0 |
| Mean seconds per run | 0.153 | 9.389 |
| Mean planner calls | 1.7 | 1.7 |
| Deterministic fallback | 20% | 80% |

The live result depends heavily on recovery. Six of eight real planning
cases used a fallback. This measures the combined workflow on small fixtures,
not general search accuracy. A separate stdio run on 14,086 visible postings
retrieved 40 summaries and returned three verified matches for a synthetic
software engineering search. Counts change as postings expire.

## Troubleshooting

- If uv reports a broken Python trampoline, run uv sync --locked --all-extras.
  Select .venv\Scripts\python.exe in VS Code. Windows Store Python is unnecessary.
- For a slow drive or stale pytest cache, use the commands above with
  `$env:UV_PROJECT_ENVIRONMENT="$env:TEMP/career-phase7-422fb10"` before sync.
- If Ollama is offline, start the local app or run ollama serve and check
  the exact installed tag. No new model is required. Use the default schema
  mode on a slow CPU. Check the tool trace before increasing timeouts.
- For empty results verify CAREER_DB and the local index with
  `uv run --locked python scripts/index_smoke.py`. Try a broader goal.
  A rejected profile requires correcting the level or location in Matching.
- If MCP fails, run from the project root with uv. Keep server stdout clean.
  Check write access to the history path. No resume or job refresh is needed.
