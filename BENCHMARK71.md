# Phase 7.1 comparative measurements

All measurements use 40 fictional postings across 13 employer labels, one synthetic
profile, a temporary FTS5 index, in-process FastMCP and at most one refinement.
The live subset comprises Java OR Python internships, Node.js and TypeScript,
backend internships open to students, and worldwide remote Python.
Every method receives the same inputs. The historical graph and Ollama adapter
come from Git commit 86febf087c6bfda4e5a4c88013660a9ca293c8bb. They call the shared
backward-compatible MCP handlers. Deterministic uses the current intent filters
and a profile match without planning. No production data enters these runs.

Rates range from 0 to 1. Dashes indicate an undefined metric.

- Valid measures the first planner response per attempted run. Tool compares its
  tool name with the expected action. Query checks for an accepted term in the
  first model argument, or a profile action on a profile goal. This is a loose
  topical check. Exact single-term outputs on the four live tasks were 0/4
  for Phase 7, 1/4 for schema and hybrid, and 0/4 for native. The model often
  returned a phrase even when asked for one term.
- Hit requires a labelled relevant record in the first retrieval page before
  filtering. Unaided requires completion with no deterministic recovery.
  Complete requires a finished graph, a retrieval, no rejected arguments or
  invented records, and a nonempty subset of the labels for positive cases.
  Negative cases require an empty result. Partial recall can count as completion.
- Precision divides relevant top-ten hits by ten even on short lists. Recall
  divides hits by all relevant records. NDCG uses log2 discount and gain 3 for
  preferred IDs, 1 for other relevant IDs. Hit, recall and NDCG exclude cases
  without positives. Most searches have few relevant records.
- Seconds include graph and in-process tool execution. P95 uses nearest rank.
  Calls and reported total tokens are means per run. Scripted calls use no
  model tokens. Rejected counts argument validation failures before dispatch.
  Claims counts rows differing from stored IDs, company, title or URLs.
  Per-goal JSON from --output includes queries, counts, IDs and reasons.

## Live subset · 4 goals

| Method | Valid | Tool | Query | Hit | Unaided | Complete | P@10 | R@10 | NDCG@10 | Mean s | P95 s | Calls | Tokens | Recovery | Rejected | Claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phase7 | 1 | 1 | 1 | 0 | 0.25 | 0.25 | 0.075 | 0.375 | 0.3832 | 9.3983 | 10.546 | 2 | 241 | 0.5 | 0 | 0 |
| deterministic | — | — | — | 1 | 1 | 1 | 0.3 | 1 | 1 | 0.133 | 0.141 | 0 | 0 | 0 | 0 | 0 |
| schema | 1 | 1 | 1 | 1 | 1 | 1 | 0.3 | 1 | 1 | 7.1095 | 9.078 | 1.75 | 279.75 | 0 | 0 | 0 |
| native | 1 | 1 | 1 | 1 | 1 | 1 | 0.3 | 1 | 1 | 21.664 | 27.313 | 1.75 | 805.5 | 0 | 0 | 0 |
| hybrid | 1 | 1 | 1 | 1 | 1 | 1 | 0.3 | 1 | 1 | 6.7655 | 9.671 | 1.75 | 279.75 | 0 | 0 | 0 |

## Scripted development · 31 goals

| Method | Valid | Tool | Query | Hit | Unaided | Complete | P@10 | R@10 | NDCG@10 | Mean s | P95 s | Calls | Tokens | Recovery | Rejected | Claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phase7 | 1 | 1 | 0.8065 | 0.931 | 0.2581 | 0.2581 | 0.1742 | 0.8719 | 0.6887 | 0.2601 | 0.344 | 1.5806 | 0 | 0 | 0 | 0 |
| deterministic | — | — | — | 1 | 1 | 1 | 0.2226 | 0.9969 | 1 | 0.2041 | 0.297 | 0 | 0 | 0 | 0 | 0 |
| schema | 1 | 1 | 0.8065 | 0.9655 | 0.9677 | 1 | 0.2226 | 0.9969 | 1 | 0.2425 | 0.375 | 1.8065 | 0 | 0.0323 | 0 | 0 |
| native | 1 | 1 | 0.8065 | 0.9655 | 0.9677 | 1 | 0.2226 | 0.9969 | 1 | 0.2399 | 0.359 | 1.8065 | 0 | 0.0323 | 0 | 0 |
| hybrid | 1 | 1 | 0.8065 | 0.9655 | 0.9677 | 1 | 0.2226 | 0.9969 | 1 | 0.2348 | 0.312 | 1.8387 | 0 | 0.0323 | 0 | 0 |

## Scripted holdout · 8 goals

| Method | Valid | Tool | Query | Hit | Unaided | Complete | P@10 | R@10 | NDCG@10 | Mean s | P95 s | Calls | Tokens | Recovery | Rejected | Claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phase7 | 1 | 1 | 0.625 | 0.5714 | 0 | 0 | 0.125 | 0.7143 | 0.4657 | 0.2266 | 0.312 | 1.625 | 0 | 0 | 0 | 0 |
| deterministic | — | — | — | 1 | 1 | 1 | 0.15 | 1 | 1 | 0.2031 | 0.359 | 0 | 0 | 0 | 0 | 0 |
| schema | 1 | 1 | 0.625 | 0.5714 | 1 | 1 | 0.15 | 1 | 1 | 0.2129 | 0.297 | 1.75 | 0 | 0 | 0 | 0 |
| native | 1 | 1 | 0.625 | 0.5714 | 1 | 1 | 0.15 | 1 | 1 | 0.1974 | 0.25 | 1.75 | 0 | 0 | 0 | 0 |
| hybrid | 1 | 1 | 0.625 | 0.5714 | 1 | 1 | 0.15 | 1 | 1 | 0.2775 | 0.313 | 1.75 | 0 | 0 | 0 | 0 |

## Injected faults · 4 goals

| Method | Valid | Tool | Query | Hit | Unaided | Complete | P@10 | R@10 | NDCG@10 | Mean s | P95 s | Calls | Tokens | Recovery | Rejected | Claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| phase7 | 0.3333 | — | — | 0.75 | 0 | 0.5 | 0.075 | 0.75 | 0.6077 | 0.1173 | 0.141 | 0.75 | 0 | 0.75 | 1 | 0 |
| deterministic | — | — | — | 0.75 | 0.75 | 0.75 | 0.075 | 0.75 | 0.75 | 0.1173 | 0.141 | 0 | 0 | 0 | 1 | 0 |
| schema | 0.3333 | — | — | 0.75 | 0 | 0.75 | 0.075 | 0.75 | 0.75 | 0.121 | 0.141 | 0.75 | 0 | 0.75 | 1 | 0 |
| native | 0.3333 | — | — | 0.75 | 0 | 0.75 | 0.075 | 0.75 | 0.75 | 0.1135 | 0.141 | 0.75 | 0 | 0.75 | 1 | 0 |
| hybrid | 0.3333 | — | — | 0.75 | 0 | 0.75 | 0.075 | 0.75 | 0.75 | 0.1172 | 0.141 | 1.25 | 0 | 0.75 | 1 | 0 |

## Interpreting recovery

- Live Phase 7 recovered on two of four tasks. One empty multiword search
  suggests an overly restrictive query. The other repeated a previous action.
  No new planning mode invoked fallback on these four tasks. Hybrid did not
  need its native retry here. The runtime differences between hybrid and
  schema are too small to justify a change in default.
- In development, the three new scripted planners each repeated an action
  once. The holdout had no recovery. The scripted planner uses the first
  substantial goal word and then profile matching. Its identical responses
  across methods test orchestration and cannot predict real model quality.
- Fault cases inject malformed output, unavailability, timeout and invalid
  MCP arguments separately. Each LLM workflow used recovery once for each
  of the first three causes. The invalid limit was blocked in every method.
  The deterministic control bypasses model failures. Phase 7 failed to
  satisfy one additional relevance check. Hybrid retries consume model budget.
- These are small CPU samples. P95 on four samples equals the maximum.
  The development goals informed refinement prompt tuning. The separately
  stored holdout was evaluated with scripted responses only.
