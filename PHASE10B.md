# Phase 10B | Search planning and Analyze My Fit

Use the shortlist to decide what to investigate. The fit report explains which passages have evidence, which are analogies and which deserve a question for the employer. It cannot predict an interview, verify the employer or submit an application.

## Windows setup

```powershell
Set-Location 'H:\JOB AGENT\career-agent'
git switch feat/phase-10b-intelligent-job-analysis
uv sync --locked --all-extras
uv run --locked --all-extras python -m career_agent.llm usage
uv run --locked --all-extras streamlit run app.py
```

For optional cloud access check that `.env` is ignored and that the second command below lists no tracked path. Keep keys in the local environment only. Restart Streamlit with the last command. Loading credentials does not authorize any request.

```powershell
git check-ignore .env
git ls-files -- .env
uv run --locked --all-extras --env-file .env streamlit run app.py
```

## Walkthrough

1. Review the profile in Matching. Verify individual project or experience passages in the knowledge base. For a synthetic example use “Implemented SQLite offline queues.”
2. In Agent Mode choose deterministic search, local AI or an explicit Groq or Gemini planner. Inspect the interpreted filters and change incorrect assumptions. Only consent to sending filters suitable for public disclosure. Inspect retrieved counts, exclusions and the actual calls. A search with zero results is bounded by the current index, search terms and budgets.
3. Choose **Analyze My Fit** on a Matching or Agent result, dashboard, saved or tracker entry. Select up to five active indexed jobs or use **Pasted description** for one unverified description. Try “Reliable background processing required.” Pasted text does not create a posting.
4. Select extraction and analysis separately. Start with rules. Optionally choose local Qwen or a cloud model for either task. Select the reviewed profile, verified knowledge base and explicit preferences as desired. **Prepare local evidence and preview** performs local retrieval.
5. For cloud analysis select individual redacted facts, shorten each to a continuous supporting passage or remove it. Inspect the final job lines and facts, including any pasted text, purpose, provider, model and conservative budget for every call. Withhold consent if anything is private or inaccurate. Approve the exact batch and click **Analyze selected jobs**. No visible result triggers automatic inference.
6. Expand each assessment. The queue example provides transferable evidence for background processing. It does not establish production reliability. Check original text, evidence IDs, gaps, model proposals and warnings before using the interview prompts. The original ranking remains independent.
7. **Prepare application** opens Phase 8 for an indexed job. Its evidence validation, approval and export controls remain separate. Fit consent never approves documents.

## Execution and trust boundaries

```mermaid
flowchart TD
    F[Reviewed public filters] --> P[Optional Phase 10A planner]
    P --> G[LangGraph action validation]
    G --> M[Restricted local MCP tools]
    M --> I[Indexed shortlist]
    I --> L[Numbered employer passages]
    T[Pasted text] --> L
    L --> R[Local per-passage retrieval]
    V[Reviewed profile and verified library] --> R
    R --> B[Bounded request preview]
    B --> C[Exact cloud approval or local model]
    C --> Q[Router and usage ledger]
    Q --> D[Local citation and eligibility checks]
    R --> D
    D --> H[Human review]
```

- The public planner receives reviewed filters, aggregated counts, exclusion reasons, remaining budget and its own previous terms. The raw goal, resumes, postings and private tracker stay local. The model proposes search_jobs with one to four complementary phrases or match_jobs. LangGraph retains execution limits, equivalent-query suppression, hard filters, ID validation and the existing MCP allowlist. No cloud model has tool access. Provider failures permit deterministic recovery.
- Fit shares the Phase 8 passage parser. It scans up to 30,000 characters and 60 passages of up to 500 characters. Priority and kind are separate. Verbatim text must exist in the original description. Review ambiguous language, combined clauses and any omitted sections manually.
- An ephemeral evidence library uses reviewed facts and verified records, excluding inferred skills. Each eligible line retrieves up to four hits using existing local BM25 and MiniLM fusion with alias expansion. BM25 works without MiniLM. The union is deduplicated by evidence ID.
- Extraction sees numbered job passages only. Assessment receives the same bounded lines and selected facts with temporary integer IDs. Both requests are built before inference. Limits are ten prioritized passages (2,100 serialized characters), six facts (260 characters each, 1,450 serialized characters total), 768 output tokens and 90 seconds per model call. At most two calls per selected job run sequentially. The byte-based preflight is conservative. See actual usage in the ledger.
- LOCAL_ONLY remains the default. Public planning uses CLOUD_PUBLIC. Cloud fit uses CLOUD_APPROVED with a fingerprint of the job, evidence and exact requests checked again before routing. Changed input requires fresh review. Cloud evidence starts unchecked. Only continuous redacted substrings qualify, with checks against dropping negation and uncertainty. Automatic contact and instruction filters are incomplete. Review names, indirect identifiers, address fragments and confidential details yourself. Do not share raw resumes. Session previews contain personal information. Usage accounting excludes prompts and outputs.
- Proposals select bounded categories, relationships, references and interview focus. Local code renders factual excerpts and suggested questions. Unknown or repeated line references are rejected. A citation cannot establish an unsupported direct relationship. Local technology checks, partial overlap, negative evidence and a small set of related skill pairs constrain classifications. Mentions do not prove proficiency. Thin or withheld evidence reduces coverage. Missing evidence leaves ability unknown.
- Explicit conflicts take priority. Unknown eligibility, unresolved constraints or ambiguous conditions can require clarification. Unsupported mandatory technical passages indicate a stretch. Supported technical overlap can yield worth applying or strong opportunity. These are review aids. Sensitive legal and personal decisions stay with the user. No ranking weights, database schema, scheduled tasks or model installations change.

## Verification and recovery

```powershell
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
uv lock --check
$env:UV_PROJECT_ENVIRONMENT = Join-Path $env:TEMP 'career-phase10b-base'
uv run --locked --exact pytest -q -p no:cacheprovider
Remove-Item Env:UV_PROJECT_ENVIRONMENT
```

If MiniLM is absent use BM25 or follow Phase 8 local setup. Check Ollama with `ollama list`. On quota exhaustion or invalid structured output inspect warnings and use rules. Wait for rolling limits to clear. Never delete usage history to unlock calls. See [BENCHMARK10B.md](BENCHMARK10B.md) for opt-in synthetic comparisons and the decision to retain the original ranker.
