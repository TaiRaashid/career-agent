# Phase 8 | Local evidence and application preparation

## Windows quick start

Use PowerShell in the repository root. Qwen3.5 2B must already be installed
for generation. No model is pulled on startup.

```powershell
Set-Location 'H:\JOB AGENT\career-agent'
Invoke-RestMethod http://127.0.0.1:11434/api/tags
uv sync --locked --all-extras
# Optional one-time public encoder download
uv run --locked --extra embeddings python scripts/install_encoder.py
uv run --locked --all-extras streamlit run app.py
```

For BM25 without encoder packages use
`uv run --locked --extra ui --extra preparation streamlit run app.py`.
The existing Matching and Agent Mode paths do not require preparation.
If Ollama is unavailable, analysis and evidence review remain available.

1. Choose Personal Knowledge Base. Import a text PDF, DOCX or pasted text.
   Use the section selector for manual projects, experience, education,
   certifications, achievements, skills or other support. A synthetic example
   is "I built a FastAPI service in Python to track library loans."
2. Open Evidence Review. Correct the extracted text and check the section.
   Only confirm statements you can defend. Remove identifiers or private
   details you do not want included. Unverified and inferred entries can
   be reviewed but cannot support generated claims.
3. Run Matching or Agent Mode. In Application Preparation choose a
   recommendation or paste an active indexed ID. The picker includes the
   agent shortlist and up to 200 entries from the matching snapshot.
4. Analyze requirements, inspect the excerpts, then choose a document and
   generate. Review the exact wording and rejected statements. Edit names,
   greetings and subjective statements yourself. Approve the current version
   to enable Markdown and DOCX downloads. Changes invalidate approval.
   Discard removes the draft from the session. Nothing is submitted.

## Architecture and data lifecycle

See the [diagram](ARCHITECTURE.md). The default evidence store is an
in-memory SQLite connection in the individual Streamlit session. Select
**Open or create local database** before importing if you want persistence.
Switching stores drops unsaved session data. It does not copy data between
stores. The opt-in file is %LOCALAPPDATA%\CareerAgent\evidence.sqlite3,
separate from career.sqlite3, the agent history and the Git checkout.
This is a single-user local application. There is no account isolation or
database encryption. Use a private Windows account and trusted loopback server.

The existing parser reads a maximum of 5 MB and 20 PDF pages. Scanned PDFs
need separate text extraction. Raw upload binaries and filenames are never
written by the evidence library. Each extracted passage stores an opaque
document ID, stable record ID, source, section, original passage, normalized
text, status, UTC timestamps and SHA-256 digest. This is passage provenance,
not a byte-for-byte archive. Edits replace the record text in place.
Headings, blank paragraphs and explicit project or employer labels separate
records. Bullets stay with adjacent context. Long passages split near sentence
or word boundaries into chunks up to 600 characters with heading context.
Complex columns, tables, undelimited employers and long claims need review.

Normalized text hashes suppress duplicate imports. Every chunk references
its record. Reindex rebuilds chunks and FTS entries and preserves unchanged
vector hashes. Deleting an entry or document removes its chunks and FTS
entries and prunes unreferenced vectors. Clear all also vacuums SQLite.
Edits and deletions invalidate the current draft and approval. This is logical
deletion, with no guarantee of forensic erasure. Backups, the source file
on your computer, other open sessions and exported copies are outside its scope.

## Retrieval

The optional [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
encoder uses the repository's quantized AVX2 ONNX file and tokenizer from
revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. The installer checks both
SHA-256 hashes. Only the installer contacts the public model repository.
The assets total about 23.5 MB under %LOCALAPPDATA%\CareerAgent\minilm-1110a243.
The runtime performs no asset downloads. CPU ONNX Runtime uses two intra-op
threads. No PyTorch, CUDA, hosted vector database or GPU is required.

We truncate at 256 tokens, batch up to 12 passages, apply attention-mask
mean pooling to token vectors and L2-normalize each 384-dimensional float32
embedding. A dot product between unit vectors is cosine similarity. SQLite
caches each vector by chunk digest and encoder revision/pooling version.
Queries are encoded on demand. This linear scan targets a small personal corpus.

BM25 uses safely quoted FTS5 tokens combined with OR. Hybrid adds reciprocal
ranks 1/(10 + rank) across lexical and semantic lists so raw BM25 and cosine
scores do not need calibration. The small constant favors top ranks in a
small library. An appropriate section receives a 1.15 multiplier. Review
search weights verified, unverified and inferred evidence by 1.2, 1 and 0.6.
Drafting filters to verified evidence first. A repeated section receives a
0.65 diversity multiplier. Keep one chunk per record and unique content.
Missing or unusable encoder files cause a labelled BM25 fallback. Explicit
semantic benchmarks fail rather than silently benchmarking lexical retrieval.
The original job LSA and recommendation ranking are unchanged.

## Generation and claim checks

The separate LangGraph validates an active non-sample job, checks the
candidate library, extracts requirements, retrieves up to eight records
and selects up to four bounded excerpts. It uses the stored job title,
skill names and responsibility cues. Full job descriptions stay outside
the model prompt. Requirement references show mentions from retrieved
evidence. Missing support means unknown. Years, degree details, legal
conditions and ambiguous clauses require manual review.

The existing loopback Ollama adapter uses constrained JSON with thinking
disabled. CAREER_AGENT_DRAFT_OUTPUT defaults to 320 tokens per attempt and
CAREER_AGENT_DRAFT_TIMEOUT to 65 seconds. There is at most one revision.
The graph has no submission, web, filesystem or tool-calling capability
available to the model. Events contain durations and counts. LangSmith
tracing is disabled around preparation. Avoid debug logging of private inputs.

The model selects and orders verbatim excerpts with numbered references and
chooses a closing. Python resolves stable IDs, checks the exact text against
the referenced verified chunk, flags novel numbers, dates, skills, employer
or qualification wording, and assembles a document using stored job fields.
An unknown ID or a valid ID attached to changed text cannot authorize a claim.
Rejected claims stay out of the draft. Exact copying is deliberately conservative
and can reject legitimate paraphrases. A user's confirmation is not independent
verification. The validator cannot prove truth, relevance or original authorship.

Formats include bullets, cover letter, professional summary, technical project,
role interest, hiring rationale and allowlisted technical screening questions.
Other questions require manual input, including demographic, legal, compensation
and authorization questions. The templates contain subjective language and a
name placeholder. Edit these before approval. User edits are explicitly
unvalidated and require a fresh human decision.

## MCP permissions

```powershell
uv run --locked --extra preparation python -m career_agent.prep_server
# Separate permission to draft with loopback Ollama
uv run --locked --extra preparation python -m career_agent.prep_server --allow-draft
```

The first server offers analyze_application(job_id, confirmed_excerpts).
The flag adds prepare_application(job_id, confirmed_excerpts, kind, question).
Run only with a trusted local host. Inputs and outputs are visible to that
host. Supply only confirmed excerpts, at most 20 of 600 characters each.
Their IDs are request-local. The process never opens the persistent library.
The existing search server and search agent allowlist are unchanged.

## Reproduce the experiments

```powershell
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
uv run --locked --extra preparation python -m career_agent.rag_eval
uv run --locked --all-extras python -m career_agent.rag_eval --vectors
# Opt in to six real local generation calls, plus any bounded revisions
uv run --locked --all-extras python -m career_agent.rag_eval --vectors --live
```

The synthetic corpus contains 24 records split across backend, data analysis
and frontend profiles. Each profile is isolated. Twelve queries each have
one labelled relevant passage, so precision at five has a ceiling of 0.2.
MRR averages reciprocal first-hit rank within the returned five. NDCG uses
binary relevance and log2 discount. No real user records enter evaluation.

| Method | Precision@5 | Recall@5 | MRR | NDCG@5 |
|---|---:|---:|---:|---:|
| BM25 | 0.150 | 0.750 | 0.7083 | 0.7192 |
| CPU MiniLM | 0.200 | 1.000 | 1.0000 | 1.0000 |
| Hybrid | 0.200 | 1.000 | 0.9583 | 0.9692 |

Hybrid placed one relevant passage second. MiniLM alone ranked best on this
small set. No broad superiority is established.

The final local Qwen3.5 2B run compared the same three fictional cover-letter
requests with empty context and with hybrid retrieval. Success means a
nonempty draft after validation. Rates include proposed rejected claims.
The empty-context prompt explicitly permits abstention.

| Condition | Drafts | Proposed claims | Unsupported | Valid references | Mean seconds |
|---|---:|---:|---:|---:|---:|
| No retrieved evidence | 0/3 | 0 | undefined | undefined | 5.896 |
| Hybrid evidence | 3/3 | 5 | 0/5 | 5/5 | 12.666 |

The no-context control returned no claims, so its claim rates have no
denominator. The experiment measures the constrained system's behavior,
not unconstrained hallucination rates. Generation time covers the whole
workflow with a warmed encoder. Python peak working set was 204.7 MiB
for the combined run and 103.6 MiB in a separate lexical-only run. These
figures exclude the Ollama process. The Windows test host used an i3-10100
and roughly 12 GB RAM. Timings and output counts vary with model warmth.
A separate Windows stdio smoke test generated a synthetic technical project
with a valid input-1 reference in 10.23 seconds.
