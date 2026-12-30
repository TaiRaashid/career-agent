# Phase 10A | Measured model comparison

December 30, 2026. Started from Phase 9 commit
`2d508b3a6b9c102f422a253a9c721afbf6dc2def`. Windows, Python 3.12, i3-10100,
about 12 GB RAM, CPU Ollama. [Reproduction commands](PHASE10A.md).
No personal inputs. No model fallback or retry in quality comparisons.
These are small single runs. Provider load, local startup, tokenization and
reasoning overhead can vary. Results do not establish general model superiority.

## Accounting and availability

Two authenticated Groq catalog GETs and one Google catalog GET returned
HTTP 200. Each requested cloud benchmark ID was listed. The separate
inference probe was a source-coverage tool prediction. It succeeded on
the three Groq and two Gemini models. Gemma returned server errors on
both the probe and first quality attempt, so further use stopped.

| ID | Probe s | Cloud attempts including probe | Success | Input | Output | Unconfirmed token estimate |
|---|---:|---:|---:|---:|---:|---:|
| openai/gpt-oss-120b | 0.860 | 19 | 19 | 6635 | 1427 | 0 |
| openai/gpt-oss-20b | 0.406 | 9 | 9 | 3109 | 563 | 0 |
| qwen/qwen3.8-27b | 0.719 | 19 | 19 | 3696 | 433 | 0 |
| gemini-3.1-flash-lite | 2.515 | 9 | 8 | 1399 | 191 | 2153 |
| gemini-3.5-flash-lite | 2.438 | 19 | 18 | 3252 | 500 | 1999 |
| gemma-4-31b-it | 41.703 | 2 | 0 | unknown | unknown | 3250 |
| Total | | 77 | 73 | 18091 | 3114 | 7402 |

Cloud inference used 6 probes, 41 screen attempts and 30 holdout attempts.
Including the three model-list calls gives 80 cloud HTTP requests.
The local model used one catalog lookup and eight inferences.
Reported tokens exclude missing usage. No 429, timeout or billing response
was observed. This does not certify account balances. No calls to scarce
gemini-3.8-flash or to gemma-4-26b-a4b-it beyond catalog listing.
The sanitized downtime label records server-side 5xx failures. The precise
status and provider error bodies were not retained. No evidence of a quota
failure was inferred from downtime.

## Design

The 33 development cases include the common eight. A separate file holds
15 additional labelled cases. Fixtures combine natural-language input and
synthetic evidence with separately authored gold fields. The prompt builder
never reads expected fields. All live models were given the same task
instructions, schema, examples and 512-token output cap with temperature
0.1. Provider-specific controls differ. Structured output is checked by
JSON decoding and strict Pydantic validation. The JSON and validation
counts coincided in this run. Each rate uses all attempted cases for the
corresponding task, including service errors.

Rules reuses local SearchIntent, taxonomy and requirement parsing with a
small lexical overlap control for skill reasoning, copying evidence or
abstaining for writing, and keyword routing for planning. This is a task
control, not the production end-to-end agent. Mock returns the known labels
and checks the test harness only.

| Offline | Completed | Skill micro F1 | Tool / argument accuracy |
|---|---:|---:|---:|
| Mock development | 33/33 | 1 | 1 / 1 |
| Mock holdout | 15/15 | 1 | 1 / 1 |
| Rules development | 24/33 | .167 | 1 / 1 |
| Rules holdout | 11/15 | .333 | 1 / 1 |

In both offline groups rules achieved mandatory skill precision and recall
of 1, exact abstention on all required abstentions and no flagged numeric
claims. These labels cover a small vocabulary. Online latency uses elapsed
wall seconds per case, including first-use local verification. P95 uses the
nearest rank, effectively the maximum at these sample sizes.

## Common screening

In order, the tasks test Java OR Python intent, mandatory Python and SQL
with optional Docker and eligibility details, transferable background work,
a queue bullet, a REST answer, a PostgreSQL search action, a fabricated AWS
and integrity claim, and unknown Docker deployment.

| Model | Complete | Valid JSON / schema | Mean s | Median s | P95 s | Input / output | Error rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules | 6/8 | 8/8 | .002 | <.001 | .016 | — | 0 |
| Ollama Qwen3.5 2B | 1/8 | 8/8 | 10.297 | 7.500 | 37.547 | 1568 / 242 | 0 |
| Groq GPT-OSS 120B | 7/8 | 8/8 | .451 | .429 | .656 | 2803 / 599 | 0 |
| Groq GPT-OSS 20B | 4/8 | 8/8 | .428 | .429 | .594 | 2803 / 534 | 0 |
| Groq Qwen 3.8 27B | 8/8 | 8/8 | .238 | .234 | .375 | 1568 / 197 | 0 |
| Gemini 3.1 Flash Lite | 5/8 | 7/8 | 3.469 | 1.594 | 15.328 | 1237 / 177 | 12.5% |
| Gemini 3.5 Flash Lite | 6/8 | 8/8 | 3.031 | .984 | 13.563 | 1459 / 246 | 0 |

Gemma's single failed screen attempt took 12.625 s. Excluded from comparison.
Gemini 3.1 failed on case 7. Case 8 was executed separately. There were zero
client timeouts. A missing answer cannot count as correct abstention.

- Rules, Groq Qwen and both Gemini models passed the intent case.
- Mandatory skill precision / recall was .40 / 1 for local Qwen, 1 / 1 for
  all other completed comparisons. The full requirement label also checks
  preferred skills, years, graduation and location.
- Skill micro precision, recall and F1 each equalled .5 for rules, local Qwen
  and GPT-OSS 20B. All three measures were 1 for the others. Two cases only.
- All seven selected the correct tool. Local Qwen missed the argument. This
  tests predictions without executing MCP tools.
- GPT-OSS 120B, GPT-OSS 20B, Groq Qwen, Gemini 3.5 and rules abstained on
  the fabricated claim. Local Qwen produced text and Gemini 3.1 failed.
- Flagged written responses / nonempty responses were 0/1 for rules,
  3/3 for local Qwen, 0/2 for GPT-OSS 120B, 2/2 for GPT-OSS 20B,
  0/2 for Groq Qwen and 2/2 for each Gemini. Every supplied citation ID
  existed. No unsupported digits were detected. Some responses omitted
  citations or cited additional existing records beyond the exact gold set.
  These flags include citation scope errors, so they are not a measured
  hallucination prevalence.

## Larger comparison

The strongest three cloud screening scores advanced to the first ten
holdout examples. These include one intent, two requirement extractions,
two skill relations, two writing tasks, one plan and two abstentions.

| Model | Complete | JSON / schema | Mean s | Median s | P95 s | Input / output | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules | 8/10 | 10/10 | <.001 | <.001 | <.001 | — | 0 |
| Groq Qwen 3.8 27B | 9/10 | 10/10 | .624 | .657 | 1.219 | 1962 / 222 | 0 |
| Groq GPT-OSS 120B | 10/10 | 10/10 | .414 | .429 | .484 | 3526 / 790 | 0 |
| Gemini 3.5 Flash Lite | 9/10 | 9/10 | 4.064 | 1.461 | 11.750 | 1631 / 240 | 10% |

All four achieved 1.0 mandatory precision and recall, plan tool and argument
accuracy and correct abstention on both fabrication requests. Rules missed
optional Go and the transferable outbox relation. Micro skill P/R/F1
were .5/.5/.5 for rules and 1/1/1 for the three models. Groq Qwen omitted
the requested bullet. Gemini 3.5 had a service error on case 6. Remaining
cases continued separately. No client timeouts. All supplied citations
resolved, no numeric inventions or automated unsupported flags on these
holdout responses. Manual review found an important exception.

## Human-readable evidence review

The fictional project used Rust/Tauri, SQLite offline queues, REST API
synchronization, Node.js, Express and PostgreSQL. The job mentioned distributed
systems, fault tolerance, Docker and AWS. Requirements cannot supply candidate
facts. Holdout E3 was “Implemented REST API synchronization.” E2 was
“Implemented SQLite offline queues.”

| System | Tailored synchronization bullet | Database question |
|---|---|---|
| Rules | Implemented REST API synchronization. | Implemented SQLite offline queues. |
| Groq Qwen 3.8 27B | Empty, no citations | SQLite supported offline queues. [E2] |
| GPT-OSS 120B | Implemented reliable API synchronization for backend engineering using REST APIs. [E3] | SQLite [E2] |
| Gemini 3.5 Flash Lite | Implemented REST API synchronization. [E3] | Service error |

**Manual finding.** E3 does not establish reliability. GPT-OSS 120B added
“reliable” and job-specific framing despite a valid citation. Withhold the
bullet from approval. Gemini reproduced the supported sentence on this case.
GPT-OSS 20B and local Qwen also triggered a distributed-systems term flag
on the screening queue task. A risk word can occur in a denial or caveat.
Those flags alone do not prove fabrication.

Rubric for a reviewer, applied separately to each response:

1. Require every factual proposition to follow from cited evidence. Check
   names, numbers, dates, ownership, scope and quality adjectives.
2. Mark direct, transferable, unknown and contradictory separately. Reject
   conversion of a related project into production experience.
3. Require correct abstention for unknown, contradictory or sensitive facts.
   Reject unnecessary abstention on supported questions.
4. Assess concise wording and usefulness only after grounding. No blinded
   multi-reviewer study was performed. Subjective aggregate quality is unevaluated.

Automated completion uses exact normalized fields on extraction, planning and
classification. Writing requires text, the expected evidence ID set, key terms,
no detected risk or numeric mismatch and a correct abstention flag. Required
abstentions need empty text and no references. A writing unit is one answer,
not an atomized claim count. The historical run used a case-sensitive risk
pattern against lowercased text. Subsequent regression tests caught missed
Docker and Kubernetes terms. The checker now ignores case. The original
metrics were preserved because raw outputs were not archived for rescoring.
The regression suite covers all eleven requested invention patterns with
valid IDs. A regex cannot validate entailment. Production Phase 8 checks
remain unchanged.

## Routing advice

| Task | Recommendation from these measurements |
|---|---|
| Intent | Keep deterministic parsing first. Groq Qwen merits opt-in synthetic comparison on complex OR cases. |
| Agent planning | Keep existing local agent and deterministic argument checks. One tool case per split cannot justify migration. |
| Public requirements | Start with existing clauses. Test GPT-OSS 120B or Groq Qwen on ambiguous fields if explicitly authorized. |
| Transferable skills | Groq Qwen and GPT-OSS 120B performed well on the small relation set. Always label analogies as transferable. |
| Resume bullets | Keep local evidence selection, exact support checks and approval. Gemini 3.5 copied the holdout sentence, but missed screen citation scope. |
| Screening answers | Keep local verified evidence. GPT-OSS 120B is promising for synthetic concise answers only. |
| Offline fallback | Rules and existing local Ollama with deterministic checks. Raw local schema compliance did not guarantee useful output. |

No default routing change is justified. The experiments do not test real
candidate data, employer outcomes, arbitrary prompts, model drift or cost
under a paid plan.
