# Phase 7.1 | Reliable local search

The model chooses a retrieval direction. Python translates that choice into
bounded searches and applies the reviewed filters to every path, including
recovery. The score, identities and links come from the existing local
matcher and typed job records. The five-tool permission boundary is unchanged.

## Run on Windows

```powershell
uv sync --locked --all-extras
uv run --locked --all-extras streamlit run app.py
```

Open Agent Mode and select Synthetic demo. Try "Java or Python internships in
Bangalore or Pune, Docker preferred". Review the filters and the candidate's
level before starting. The UI shows the active query groups, offsets,
eligible counts, rejection totals, unique employers, latency and recovery
events. Only summary counts, timing, reason codes and redacted arguments are
checkpointed. The standalone Matching view still works without agent extras.

| Variable | Default | Behavior |
|---|---|---|
| CAREER_AGENT_METHOD | schema | schema, native or hybrid |
| CAREER_AGENT_DETERMINISTIC | false | Skip model decisions and rank the profile |
| CAREER_AGENT_PAGE_SIZE | 50 | Between 1 and 50 records per search page |
| CAREER_AGENT_CANDIDATES | 120 | Between 1 and 500 candidates per run |

See .env.example and PHASE7.md for the existing 4096-token context, local
endpoint, 35-second request timeout, five model calls, eight tool calls,
two refinements and 120-second deadline. Tool limits can stop retrieval
before the candidate cap. The cap applies to returned candidates. The
profile matcher may score more rows internally before selecting its top 50.

## Query semantics and limitations

- SearchIntent uses longest non-overlapping matches from taxonomy.py. Every
  required skill and at least one member of each OR group must be evidenced.
  Use canonical taxonomy names when editing OR groups. Preferred skills,
  preferred remote and student cues influence ordering. Exclusions veto
  results. Roles and aliases are alternatives. Unknown geography is rejected.
- A required remote flag, explicit city, hard posting age or student evidence
  excludes unknowns. Date limits use UTC. Student cues are a small set of
  posting phrases. Check the employer's eligibility text before applying.
  These are evidence filters, not proof of qualifications or work rights.
- This is a limited grammar. Review ambiguous negation, multi-clause
  requirements, technology lists and unrecognized titles. Arbitrary Boolean
  expressions, unlisted cities and unseen vocabulary may be misinterpreted.
  Employer diversity promotes one record per employer before filling extra
  slots. It can displace a higher-scoring repeat employer.
- Existing search_jobs calls keep their original semantics and order. With
  mode indexed and alternatives supplied alone, the server binds up to
  12 independent FTS5 phrases. Title has weight six in BM25. Each list
  breaks ties by ID. Interleaving and deduplication precede the offset slice.
  Changing the index during a run can shift pages.
- Refinement uses the last three query summaries, exclusion counts, remaining
  budgets and eligible count. It can broaden retrieval with individual
  terms, aliases or a profile match. It cannot change hard filters. Equivalent
  actions and duplicate dispatches are blocked. Hybrid tries schema first
  and permits one native retry per decision on failure or repetition within
  the shared budget. Schema remains the default.
- Reasons distinguish invalid structured action, model timeout, empty
  retrieval, overly restrictive multiword query, no eligible matches,
  repeated action, exhausted budget, unavailable model, intent interpretation
  failure and rejected tool arguments. Multiple reasons can co-occur.
  A restrictive query is a diagnostic heuristic. Invalid intent requests
  correction. A rejected tool argument stops execution. These are separate
  from a successful deterministic recovery.

## Evaluation

The pinned comparator requires Git history containing the Phase 7 commit.
Run from the repository root. The comparison uses temporary databases.
Use a new output file for each result set.

```powershell
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
New-Item -ItemType Directory -Force .cache | Out-Null
uv run --locked --extra agent python -m career_agent.comparison --output .cache/mock.json
uv run --locked --extra agent python -m career_agent.comparison --holdout --output .cache/hold.json
# Opt in to local Ollama inference
uv run --locked --extra agent python -m career_agent.comparison --live --subset --output .cache/live.json
uv run --locked --extra agent python scripts/evaluate_agent.py --live
```

Omit --subset to evaluate every development goal live. The eight holdout
goals are loaded only with --holdout. Keep them out of prompt development.
The original ten-case script retains the Phase 7 exact-ID definition.
The expanded comparison measures clean partial completions and separately
reports recall. See [benchmark tables and definitions](BENCHMARK71.md).

### Original ten-case live replay

| Measure | Phase 7 rerun | Phase 7.1 |
|---|---:|---:|
| Overall fallback | 8/10 | 3/10 |
| Fallback excluding injected faults | 6/8 | 1/8 |
| Completed after recovery | 10/10 | 10/10 |
| Mean seconds | 9.005 | 9.874 |
| Mean planner calls | 1.7 | 1.7 |
| Invalid dispatched calls and unsupported records | 0 | 0 |

The remaining real recovery occurred on Rust with unknown location.
Profile matching also found no verified eligibility, so the result stayed
empty. Both injected faults recovered. The original baseline recorded
fallback flags but lacked detailed reason codes. The expanded comparator
infers legacy reasons from observed actions and page sizes. The current
graph records reasons directly. These local CPU measurements are single runs.
More planning context and extra candidate work can increase latency.
