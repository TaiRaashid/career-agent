# CareerAgent | Phase 4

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
boards, Himalayas or Remotive.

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
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Fixtures use temporary databases and mocked HTTP. The optional live commands
above are separate from the tests.
