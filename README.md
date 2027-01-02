# CareerAgent

Created by Raashid Tai · [Architecture](ARCHITECTURE.md) · [Evaluation](BENCHMARK10B.md)

CareerAgent searches employer boards, compares openings with your experience
and shows the passages behind each assessment. Review a draft before exporting
it and submit applications yourself. The app runs locally. Optional cloud
analysis requires explicit approval.

## What to try first

Open **For you** and paste a resume or upload a text PDF or DOCX. Choose **Review
profile**, correct the skills, roles, locations and career level, then **Find jobs
for me**. The app looks for shared skills in the local index and returns up to
three distinct openings. **Why this job?** opens a local evidence review.
Use **Edit inputs** to change the comparison or preview a model request.
If your index is empty, run `uv run --locked --extra web career-ingest` from
the repository root, then choose **Recheck index**. This contacts configured
public sources. You can also go straight to **Fit check** with a pasted posting.

[Requirements](docs/REQUIREMENTS.md) · [System design](docs/SYSTEM_DESIGN.md) ·
[Reproducible portfolio demo and limitations](docs/PORTFOLIO_DEMO.md)

## See what counts as evidence

In **Fit check**, keep headings and line breaks when pasting a job. Open
**How the posting was read** to check the sections. Compare "Python" in a
skills list with "Built a Python API" under Projects. The second line describes
work you can discuss. Company descriptions and benefits do not establish
candidate requirements.

In **For you**, review your profile and expand **Ranking options**. Local rules
work without a key. MiniLM is optional and needs the installed encoder and
embedding dependencies. A selected language model can only reorder the final
shortlist. Check any outgoing excerpts before approving a cloud request.

New and changed postings are parsed during ingestion. To prepare older
postings offline, close the app and run this once from the repository root.

```sh
uv run --locked --extra web python -c "from career_agent.storage import backfill; print(backfill())"
```

This writes derived job data to your existing index. Zero means no rows needed
backfilling. Without this step, shortlist comparisons parse missing rows on demand.
See [ranking and evaluation](ARCHITECTURE.md#structured-shortlist) for limits.

## Start the local web workspace

Use Python 3.12, uv and Node.js 22.12+ with npm. From the repository root,
build the React interface once, then start the Python app.

```sh
npm --prefix web ci
npm --prefix web run build
uv run --locked --extra web career-ui
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). For later launches repeat
only the last command. Rebuild after pulling web changes. Use a private
computer and keep the server on loopback. It has no login.

1. In **Fit check**, paste a job description and your experience or upload
   a text PDF or DOCX up to 5 MB. Review the extracted text before continuing.
   Each nonempty line is treated as your assertion for this check only.
2. Choose **Local rules** and **Analyze fit**. Inspect the cited examples
   and the first unsupported requirement. Missing evidence may mean a gap
   in the supplied text or a missed match. Check eligibility yourself.
3. For **Find jobs**, populate an empty index from configured public sources
   with `uv run --locked --extra web career-ingest` in the same directory.
   Refresh the tab before entering personal data. Search, shortlist and
   open a role, then choose **Use in fit check**. Verify it on the employer site.

The index persists locally. Reloading clears your shortlist, inputs and results.
The web workspace does not submit applications. Use the full Streamlit app
below for Agent Mode, saved evidence, application drafting and tracking.

### Use your own model

Local rules need no key or model download. For Ollama, set
`CAREER_AGENT_MODEL` to an installed local tag in a private, ignored `.env`
file and run `uv run --locked --extra web --env-file .env career-ui`.
The default tag is `qwen3.5:2b`. Model compatibility varies.

For optional cloud review add your own `GROQ_API_KEY` or `GEMINI_API_KEY`
to that file and start with the additional flag.

```sh
uv run --locked --extra web --env-file .env career-ui --allow-cloud
```

Choose a configured model under **Review with**. Inspect both request bodies.
Remove private text by editing your inputs and previewing again. **Approve
and send once** allows up to two requests to that provider. Redaction may
miss identifiers. Your provider's pricing, quota and retention terms apply.
Loading credentials alone sends no requests. Never share your .env file.

## Lightweight Streamlit quick check

From a checkout with Python 3.12 and uv, run

```sh
uv run --locked --extra ui streamlit run demo.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

The first run downloads dependencies. Paste the requirements from one opening
and a few truthful resume bullets. This quick check runs in memory on the
Streamlit server with local rules and BM25. It calls no AI service and
reads no personal database. Use your own machine for private text.

Choose **Try a fictional example** to explore without sharing a resume.
Change AWS from preferred to mandatory and add an AWS example to see which
evidence changes the recommendation. Only this fictional mode offers an
optional local Ollama comparison. Open Technical details for raw suggestions.

## Use an installed Ollama model

Run this read-only check to list local tags. It exits with a message if
the configured model is missing. It never pulls weights or sends prompts.

```sh
uv run --locked python -m career_agent.llm.local
```

Copy an exact installed tag into your private `.env` as `CAREER_AGENT_MODEL`.
For a nonstandard port, set `CAREER_AGENT_ENDPOINT=http://127.0.0.1:11500`.
Use only an Ollama server you control. Restart the process after changes.
The default remains `qwen3.5:2b` on port 11434. Check that the model can
return structured JSON using the fictional demo before working with personal
evidence. Native tool calling also needs support from the model.

```sh
uv run --locked --env-file .env python -m career_agent.llm.local
uv run --locked --extra ui --env-file .env streamlit run demo.py --server.address 127.0.0.1 --browser.gatherUsageStats false
uv run --locked --all-extras --env-file .env streamlit run app.py --server.address 127.0.0.1
```

For the full workflow, use **Analyze My Fit** with a pasted posting or run
`uv run --locked career-ingest` to fetch configured public boards.
Each user supplies their own optional cloud keys. Never commit credentials,
personal stores or resumes. See [Contributing](CONTRIBUTING.md) for extension points.

## Analyze My Fit

From Matching, Agent Mode, Daily dashboard, Saved or Applications choose
**Analyze My Fit**. Alternatively paste a vacancy on the analysis page.
Prepare a local evidence preview and compare cited requirements with your
reviewed profile. Local rules are selected initially. Cloud analysis needs
an explicit request review and approval. Document generation stays local.

```powershell
uv sync --locked --all-extras
uv run --locked --all-extras streamlit run app.py
```

See [Phase 10B](PHASE10B.md) for the optional provider setup and walkthrough.
The [comparison](BENCHMARK10B.md) explains where the models overstated fit
and why the default ranking is unchanged.

## Model evaluation

Search planning and fit default to local operation. Matching and draft
generation stay local even with an authorized cloud planner. Open
**AI evaluation** for a synthetic comparison or use the offline CLI below.
Mock replays labels to exercise the harness. Rules is the deterministic control.

```powershell
uv run --locked python -m career_agent.llm run --split dev
uv run --locked python -m career_agent.llm run --split holdout
```

See [Phase 10A](PHASE10A.md) for opt-in Groq, Google and Ollama evaluation,
budgets and privacy. [Measured results](BENCHMARK10A.md) include a valid
citation accompanying an unsupported factual claim. All real drafts still
go through the Phase 8 evidence checks and user review.

## Daily job search

Use **Preferences** to enter target titles, or review your profile in Matching.
Open **Daily dashboard** for new sightings, publication dates, saved jobs
and optional feedback ranking. **Applications** tracks manual updates and
hands active jobs to Application Preparation. By default these three pages
share a temporary journal. Open persistent storage before entering anything
you want to keep. The app never applies or contacts an employer.

```powershell
uv sync --locked --all-extras
uv run --locked --all-extras streamlit run app.py
```

[Phase 9 guide](PHASE9.md) includes incremental refresh, ten additional
verified boards, optional scheduling and privacy controls. The
[measurements](BENCHMARK9.md) explain why the baseline stays selected.

## Local evidence and application preparation

From PowerShell, launch the local UI with lexical evidence retrieval.

```powershell
uv run --locked --extra ui --extra preparation streamlit run app.py
```

For optional CPU MiniLM retrieval, install the pinned public encoder once
and include the embeddings extra when launching.

```powershell
uv run --locked --extra embeddings python scripts/install_encoder.py
uv run --locked --all-extras streamlit run app.py
```

Import excerpts in **Personal Knowledge Base**. Correct and confirm facts
in **Evidence Review**. Run Matching or Agent Mode, then choose a posting in
**Application Preparation**. Inspect the requirement links and approve the
exact edited version before downloading Markdown or DOCX. No submission occurs.
Evidence defaults to session memory. Local SQLite persistence requires explicit
opt-in. Read [Phase 8](PHASE8.md) before working with personal information.

## Phase 7.1 search

Agent Mode now previews editable preferences, including required skills,
OR groups, exclusions, cities, remote policy, student evidence and freshness.
Try "Java or Python internships in Bengaluru or Pune, Docker preferred".
Review the filters before running. Schema planning remains the default.
See [the reliability guide](PHASE71.md) and [measured comparison](BENCHMARK71.md).

## Optional local agent

Use **Agent Mode** in the sidebar for bounded, read-only searches with Ollama.
The original Matching mode works independently. No automatic model downloads.

```powershell
uv sync --locked --extra agent --extra ui
Invoke-RestMethod http://127.0.0.1:11434/api/tags
uv run --locked --extra agent --extra ui streamlit run app.py
```

Select Synthetic demo and try "Find software engineer jobs in India".
For a reviewed profile, first use Matching and update the evidence, then
switch modes. Agent Mode uses India and worldwide location evidence only.
Always check dates, eligibility and employer links before applying.
See [Phase 7](PHASE7.md) for permissions, evaluation and troubleshooting.

CareerAgent indexes public postings and ranks jobs against a resume locally.
No API key, paid service or hosted language model is required. Nothing applies
to jobs. Eight MCP tools and an optional Streamlit app share one SQLite index.

**[Phase 4 guide](PHASE4.md)** covers uploads, ranking, LangSearch, zero-cost
discovery and Codex MCP setup. For a local-only review use the Streamlit app.
MCP inputs and profile outputs are visible to the calling host.

## Start here

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
from the repository root. The project pins Python 3.12.

```powershell
uv sync --locked
uv run --locked career-ingest
uv run --locked python scripts/match_demo.py
uv run --locked --all-extras streamlit run app.py
```

Open http://127.0.0.1:8501 to paste text or upload a PDF or DOCX. The demo uses
synthetic skills and real stored jobs via process_resume and match_jobs.
For a separate offline sample check run `uv run --locked python scripts/smoke.py`.
Inspect saved jobs with `uv run --locked python scripts/index_smoke.py`.

Start the server directly with `uv run --locked career-agent`. It waits for MCP
messages on stdio. Use Ctrl+C to stop it. No API keys are required for public
boards, Himalayas, Remotive, Jobicy, Arbeitnow or We Work Remotely.

## See more employers

The UI defaults to one opening per employer and 25 entries per page. Expand
additional openings at each employer, or switch to pure relevance, a cap of two
or five, or grouped results. Choose 10, 25, 50 or 100 entries and change pages.
Save and dismiss actions persist locally by posting ID. Saved and dismissed
views reflect the current matching profile, active postings and filters.
Use the description toggle to read the full indexed text. Confirm current
availability, country restrictions and work authorization at the source.

The sidebar starts at 500 postings per retrieval pass unless CAREER_PASS_SIZE
is set. Increase it up to 2,000 or choose Exhaustive for all visible jobs.
The optional semantic pool defaults to 500 and accepts 1-2,000. Smaller pools
can fall back to lexical scoring. Filters and paging reuse the current ranking.
Inspect source timestamps and failures under Index coverage and refresh history.
Refresh manually in the terminal. A full refresh may take several minutes.

Run an offline comparison with a synthetic India entry-level engineering profile.

~~~powershell
uv run --locked python scripts/diversity_demo.py
~~~

## Matching quality and coverage

Review the parsed profile in Streamlit and choose **Update ranking** after
editing skills, qualifications, experience, enrollment, graduation year or
internship availability. Blank experience means unknown. Enter 0 for none.
Only evidenced skills count directly. Check employer restrictions before applying.

Run these offline checks from a checkout with Phase 4 history.

~~~powershell
uv run --locked career-stats
uv run --locked python scripts/evaluate.py
uv run --locked python scripts/evaluate.py --index
~~~

The first command summarizes the local index. The second uses synthetic data.
The last compares bounded and exhaustive lexical results for two profiles on
saved jobs. Set CAREER_PASS_SIZE to change each pass (MCP default 200, range 1-2000).
MCP match_jobs accepts exhaustive=true for a full scan.
See [architecture and measurement details](ARCHITECTURE.md).

### Add public boards

Use a UTF-8 CSV with header company,provider,board or a JSON array of objects
with those fields. GitLab,greenhouse,gitlab is an example row. Use greenhouse,
lever, ashby or smartrecruiters and a public company identifier. The discovery CLI
accepts up to 1,000 rows and 500,000 bytes. Review the employer name independently.
The [seed registry](src/career_agent/boards.csv) is also an example file.

~~~powershell
uv run --locked career-discover --import-boards ./boards.csv --budget 10
uv run --locked career-discover --budget 10
uv run --locked career-discover --budget 0
uv run --locked career-ingest
~~~

The first command queues and verifies new boards. The second continues pending
work, including retries when due. Zero budget shows recent discoveries without
checking boards. Duplicate keys and disabled sources are skipped. Board verification
does not ingest jobs. The legacy career-ingest --import-boards option still
verifies and snapshots up to 100 imports immediately.

Only review pages whose terms you have checked and whose exact URLs you have
added to CAREER_ALLOWED_URLS. Search results never authorize a page visit.
The second command below requires a locally supplied LANGSEARCH_API_KEY.

~~~powershell
uv run --locked career-discover --page https://example.org/careers --budget 3
uv run --locked career-discover --langsearch --role "backend developer" --region India
~~~

Leave LEVER_PAGES unset for single-request retrieval. Setting it enables
[Lever skip/limit pagination](https://github.com/lever/postings-api) in batches
of 100 with a 1-20 page budget. A full last page at the limit reports an
incomplete fetch and protects the previous snapshot.

## Inspector

With [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) and a
supported Node.js version, e.g. 24.22.1 or later in the 24.x line, run

```powershell
npx.cmd -y @modelcontextprotocol/inspector@latest uv run --locked career-agent
```

On other platforms use npx. Keep the printed local URL private. Inspector starts
its own server. For manual configuration choose STDIO, command `uv`, arguments
`run --locked career-agent`. Increase the client timeout for large refreshes.
Open Tools and use these inputs, leaving omitted optional fields unset.

| Tool | Example arguments | What to check |
| --- | --- | --- |
| get_candidate_profile | `{}` | Fictional student |
| search_jobs | `{"query":"Python","location":"Remote"}` | Sample job-001 |
| get_job_details | `{"job_id":"job-001"}` | Full sample description |
| get_source_status | `{}` | Configuration, enabled sources, recent runs, counts and errors |
| refresh_job_index | `{}` | Populate the local index from enabled sources |
| refresh_job_index | `{"keys":["lever:meesho","ashby:linear"]}` | Refresh selected sources |
| search_jobs | `{"mode":"indexed","query":"python","limit":5}` | Local FTS page and next_offset |
| search_jobs | `{"mode":"indexed","location":"India","title":"engineer"}` | Filter the saved catalog |
| get_job_details | `{"mode":"indexed","job_id":"<paste a returned ID>"}` | Stored description and links |
| search_jobs | `{"mode":"live","company":"GitLab","title":"engineer"}` | Direct employer board fetch |

### Search behavior

- `sample` remains the default. `indexed` reads SQLite only, even after an outage.
  `live` fetches matching enabled company boards on every call and does not update
  the index. Use `refresh_job_index` for durable updates and aggregator results.
  Live details use the individual GET for Lever and Greenhouse and a board fetch
  for Ashby. Use indexed details for feeds and career pages.
- Pass the same mode and job_id to details. All searches return summaries,
  `errors` and `next_offset`. Set `offset` to that value until null. Page size
  `limit` defaults to 25 and accepts 1-100. Maximum offset is 1,000,000.
  Prefer indexed pagination since live pages re-fetch. Results can shift after a refresh.
- Filters combine with AND. Indexed `query` matches all FTS5 tokens in title,
  company, location or description. Each `keywords` item is a literal FTS phrase.
  Example: `{"mode":"indexed","keywords":["machine learning","python"]}`.
  Punctuation follows SQLite tokenization. Sample and live use substring matching
  for query (title, company, skills) and keywords (title, skills, description).
  Company and title use case-insensitive substrings. Location uses a substring
  except in sample mode where it is exact. A location match cannot prove eligibility.
- Missing attributes are null. Dates preserve source precision where possible.
  The new attribution and expires_at fields accompany the original normalized
  record. Keep attribution and links visible. Consult status for snapshot age
  and unresolved failures. Failed live requests never return sample jobs.

## Manage sources without editing Python

Use `discover_job_sources` with one of these argument objects. Registry changes
persist in the selected database. Upsert verifies a nonempty board and indexes
its public listings. Reuse the same provider and slug to change its display name.

```json
{"action":"upsert","board":{"provider":"ashby","board":"linear","company":"Linear"}}
{"action":"verify","key":"ashby:linear"}
{"action":"disable","key":"ashby:linear"}
{"action":"enable","key":"ashby:linear"}
{"action":"web","role":"software engineer"}
{"action":"page","url":"https://example.org/careers"}
```

Verification may contact a provider. Disabled sources disappear from retrieval.
Enable before reverifying. The default web provider needs a Brave key and returns candidate links only.
Select langsearch with its own key for verified board discovery and provenance. The page example is illustrative and blocked by default. Approve
only exact public URLs whose terms and permissions allow this use. Page discovery
checks robots, extracts JSON-LD and links, and verifies newly detected boards
before registering them. Revisit via the page action to refresh page data.
See [architecture and safety](ARCHITECTURE.md) for limits and source policies.

## Optional configuration

Copy [.env.example](.env.example) to an untracked .env only if needed. Use process
environment variables or explicitly load the file from the project root.

```powershell
uv run --env-file .env --locked career-agent
uv run --env-file .env --locked python scripts/index_smoke.py --refresh
```

Use a consistent working directory or absolute CAREER_DB path across clients.
Do not put credentials in MCP arguments or commit SQLite data. Set provider keys
only when your account permits local use. Jooble and Adzuna are skipped without
credentials. For query feeds the refresh tool accepts a public role from
`software engineer`, `data engineer`, `product manager`, `intern` or `designer`, plus `backend developer` and `software engineering intern`.
Himalayas, Jooble and Adzuna also use region `India`, `United States` or `United Kingdom`.
Defaults are software engineer and India. No free-form resume text goes to feeds.

## Offline checks

```powershell
uv run --locked pytest -q
uv run --locked --all-extras pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Fixtures use temporary databases and mocked HTTP. The optional live commands
above are separate from the tests.
