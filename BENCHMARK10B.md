# Phase 10B measurements

**Decision.** Keep local rules and existing ranking as defaults. Cloud planning successfully drove a search. The paired fit trial gives no evidence of improved extraction over rules. Model proposals were useful to inspect precisely because several overstated the evidence. [Phase 10A](BENCHMARK10A.md) tested different tasks and remains unchanged.

## Offline comparison

The 34 short hand-labelled pairs in `fit_eval.py` have one gold passage each. The synthetic profile reports one year, no current enrollment, graduation in 2028 and a required India location. Labels cover aliases, generic keyword overlap, contradictory or absent evidence, experience, remote exclusions, students, salary, injection and ambiguous language. Development and holdout are separate. The live sample reuses the first four development pairs and first holdout pair.

| Rules | Extraction precision / recall | Direct | Transferable | Missing | Review | Valid evidence refs | Complete |
|---|---|---|---|---|---|---|---|
| Development | 24/24 each | 4/4 | 2/2 | 4/4 | 11/11 | 10/10 | 24/24 |
| Holdout | 9/10 each | 2/2 | 2/2 | 1/2 | 2/2 | 6/6 | 9/10 |

Zero erroneous explicit conflict decisions in 34 cases. No unsupported direct matches in six direct claims. “Go preferred.” was ambiguous to the classifier and missed the expected skill and missing-evidence labels. These small single-passage cases favor a rule-based parser. Do not extrapolate to recall on full postings.

## Paired synthetic live run

Extraction hits require the exact line, kind and priority. Precision divides hits by all predicted items including duplicates. Recall divides by gold count. Raw relation uses the first proposed relationship. Complete requires the extraction hit, correct final relationship and conflict decision, and valid calls when using models. Mean seconds sum provider durations per pair including errors, excluding retrieval. Each model attempted ten calls for five cases.

| Route | Extraction P / R | Raw relationship | Unsupported raw direct / direct | Complete | Mean seconds | Confirmed tokens in / out |
|---|---|---|---|---|---|---|
| Rules | 100% / 100% | 5/5 | 0/1 | 5/5 | 0 model time | 0 / 0 |
| Ollama qwen3.5:2b | 12.5% / 20% | 1/5 | 4/5 | 1/5 | 16.619 | 958 / 442 |
| Groq openai/gpt-oss-20b | 60% / 60% | 3/5 | 1/2 | 3/5 | 1.031 | 3057 / 902 |
| Google gemini-3.1-flash-lite | 50% / 40% | 2/5 | 2/3 | 2/5 | 10.984 | 632 / 334 |

**Observed proposals and local decisions**

| Job and evidence | Local Qwen | GPT-OSS 20B | Gemini 3.1 | After checks on each route |
|---|---|---|---|---|
| Python required, Python services | Direct | Direct | Direct | Direct |
| Reliable background processing, SQLite offline queues | Direct | Direct | Direct | Transferable |
| AWS required, Rust application | Direct | Missing | Missing | Missing |
| Students only, reviewed enrollment false | Direct | Missing | Server error | Review and explicit conflict |
| Reporting pipelines, PostgreSQL analytics | Direct | Transferable | Direct | Transferable |

Each route after local checks had 1/1 direct, 2/2 transferable, 1/1 missing, 1/1 review, 0/5 wrong conflicts, 3/3 valid emitted references and 0/1 unsupported direct claims. Correct abstentions include leaving student evidence unresolved while applying the separate enrollment conflict. These final decisions share the same safeguards. The false-direct metric measures one type of unsupported factual claim. It cannot certify factual accuracy. Interview usefulness and prose quality have no independent human rating. Manual inspection of the table illustrates why offline queues cannot establish reliability at production scale.

Gemini 3.1 returned two server errors, on extraction for Python and assessment for students. Failed requests were counted. Remaining distinct cases continued separately without replaying failures. In a separate one-pair smoke test Gemini 3.5 Flash Lite extracted the Python case and GPT-OSS 120B assessed it correctly in 2.640 seconds combined (542 tokens). This cannot establish a model preference.

## Request accounting

The initial rolling ledger already held 77/100 cloud attempts. The session added 23 attempts (21 succeeded), reaching the rolling ceiling. Groq qwen/qwen3.8-27b planned once (217 input and 28 output). Google gemini-3.5-flash-lite extracted once (60 and 42). Groq openai/gpt-oss-120b assessed once (331 and 109). The other 20 attempts are in the table. Total confirmed cloud usage was 4,297 input and 1,415 output tokens. Another 4,187 estimated tokens remained reserved for unconfirmed usage. No full comparison of the recommended large models was possible within the ledger. Cloud inputs were synthetic only.

## Local index demonstration

On a temporary SQLite backup a synthetic India entry-level software search with Java, Python and SQL took 4.594 seconds with one Groq Qwen planner call. The MCP trace recorded get_source_status, three search_jobs and match_jobs pairs (50, 50, 20 candidates) and get_job_details. Combined terms included software engineer, SDE, SWE and software developer. Three verified indexed results survived without fallback. This checks integration, with no relevance labels or evidence of a recall gain.

| Indexed result | Original score | Local direct technical passages | Advice |
|---|---|---|---|
| Hevo Data SDE I | 83 | 2/5 | Requires clarification |
| Hevo Data Associate SDE | 75 | 2/8 | Requires clarification |
| Himalayas Fresher Software Developer | 69 | 2/6 | Requires clarification |

The synthetic project [demo] said “Implemented REST API synchronization in Java with PostgreSQL and SQL.” For SDE I the REST lines had support, the Java, TypeScript and Python combination was partial, and duration and degree needed review. A template question is “REST — How would you make retries safe after a network timeout?” These are local snapshot observations. Verify openings independently.

A temporary tracker entry for the third result moved from Preparing to Ready to apply. A separate local Phase 8 Ollama resume bullet run took 10.125 seconds, used one attempt, retained one cited claim and rejected zero. The smoke harness rendered a 36,629-byte DOCX in memory. No personal data, permanent draft, user approval or application submission was involved.

## Shortlist experiment

Three Phase 9 synthetic interest sets share 22 labelled title and technology records and the same candidate exclusions. The control uses existing baseline ranking. LSA adjusts that score by 10% toward similarity. The other routes reuse the local evidence retrieval implementation on job text in a temporary library, including SQLite FTS5 BM25. This isolates retrieval from provider and pagination differences.

| Route | P@10 | R@10 | NDCG@10 |
|---|---:|---:|---:|
| Existing deterministic | .7667 | .9583 | .9359 |
| FTS5 BM25 | .7667 | .9583 | .9337 |
| LSA adjustment | .8000 | 1.0000 | .9749 |
| MiniLM CPU | .7667 | .9583 | .9468 |
| Hybrid | .7667 | .9583 | .9423 |

Peak process memory was 211.4 MiB. MiniLM took 1348.5 ms cold and 3.6 and 2.4 ms warm. Existing bounded batches and content/version caching stored 21 distinct vectors for 22 records. MiniLM gained .0109 NDCG over the control without a precision or recall gain. LSA led this tiny comparison. A persistent full-index vector migration and new default weights are unjustified on this evidence.

## Reproduction

```powershell
Set-Location 'H:\JOB AGENT\career-agent'
uv sync --locked --all-extras
uv run --locked --all-extras python -m career_agent.fit_eval --verbose
uv run --locked --all-extras python -m career_agent.shortlist_eval
uv run --locked --all-extras python -m career_agent.llm usage
```

The shortlist experiment requires the existing Phase 8 MiniLM files. Live commands below are separate opt-ins. Check available rolling quota before each. The paired route uses up to ten requests, split uses two. The evaluator stops on provider failure and waits once on a local minute-budget rejection. Do not rerun to replace failures.

```powershell
uv run --locked --all-extras python -m career_agent.fit_eval --live qwen3.5:2b
uv run --locked --all-extras --env-file .env python -m career_agent.fit_eval --live openai/gpt-oss-20b
uv run --locked --all-extras --env-file .env python -m career_agent.fit_eval --live gemini-3.1-flash-lite
uv run --locked --all-extras --env-file .env python -m career_agent.fit_eval --live split
```

Final verification passed 241 tests with extras, 185 in the isolated base environment with 13 skipped, Ruff lint and formatting, and lock consistency.
