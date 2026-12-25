# Local matching and zero-cost discovery

Start in the repository root. Use Python 3.12 through uv. Public ingestion, parsing,
SQLite matching, optional local embeddings and the browser UI all work without
credentials, paid cloud services or a hosted language model. Public ingestion
needs internet access. Once populated, the index is usable offline.

## Run a complete example

```powershell
uv sync --locked
uv run --locked career-ingest
uv run --locked python scripts/match_demo.py
uv run --locked --extra semantic python scripts/match_demo.py --semantic
uv run --locked --all-extras streamlit run app.py
```

If a running Windows MCP server locks career-agent.exe, stop that connection
before syncing or choose another local environment in this PowerShell session
with `$env:UV_PROJECT_ENVIRONMENT="$PWD/.cache/phase4"`. Use the same environment
for later commands. Restart an existing MCP host after updating the code.

The demo sends synthetic skills through both MCP tools over stdio. It uses real
indexed openings, reads no personal files and makes no provider requests. An
empty index is reported explicitly. The local UI listens on 127.0.0.1:8501 by
default. Paste text or upload one file. Review the extracted evidence before
drawing conclusions. A score measures overlap, not hiring probability.

## Private inputs and outputs

The UI runs in memory, disables Streamlit usage statistics, and makes no web
search or ingestion requests. Do not expose the server to the public internet.
The parser accepts text up to 100,000 characters, text PDFs up to 20 pages,
and DOCX body paragraphs. Uploads are limited to 5 MB. No OCR or external
document service is used. Use trusted files. Scans, complex layouts and tables
can lose information. No raw resume, profile or vector is written to SQLite.

The MCP client sees its own tool arguments and returned fields. An AI host may
retain these in its conversation or logs. Use Streamlit for private-only review.
For a trusted local MCP host, place a file such as cv.pdf in the ignored
`uploads/` directory. The server accepts a simple basename, rejects paths and
symlinks, reads the file in place and leaves the original under your control.
Only use non-sensitive examples when testing in a cloud-connected host.

Example `process_resume` input

```json
{
  "text": "Skills: Python, SQL, FastAPI, Git\nProjects: Local indexing demo",
  "roles": ["backend developer", "software engineer"],
  "locations": ["India"],
  "level": "entry",
  "years": 0
}
```

Replace text with `"filename":"cv.pdf"` for file input. Explicit preferences
override headings in the document. Supported levels are intern, entry,
experienced and any. Review and edit the returned profile before passing it
to `match_jobs`. A minimal input also works directly.

```json
{
  "profile": {
    "skills": ["Python", "SQL", "FastAPI"],
    "roles": ["backend developer", "software engineer"],
    "locations": ["India"],
    "level": "entry"
  },
  "limit": 10,
  "use_semantic": true
}
```

Output includes a job summary, source and application links when supplied,
attribution, location status, score components, matched skills, other skills
mentioned, and potential unmet requirements. If only a source URL is supplied,
open that posting to find its official application process. Never infer an
application URL. Treat every external link and description as untrusted.

## Refresh and expand coverage

```powershell
uv run --locked career-ingest --source lever:hevodata --source ashby:aiprise
uv run --locked career-ingest --source himalayas --region India --role "software engineering intern"
```

Each refresh reports per-source counts, elapsed seconds, active records, unique
postings, duplicates, skips and errors. A failed provider or a selected refresh
with no attempted sources returns nonzero. Inspect cooldowns with
`get_source_status`. One snapshot per feed is retained, so another successful
query replaces the old window. There is no scheduled refresh.

[Himalayas](https://himalayas.app/api) defaults to country-filtered recent search
using one-based pages. Set HIMALAYAS_MODE=browse to walk the unfiltered cursor
feed instead. Browse ignores role and applies country and time-zone restrictions
locally. The limits HIMALAYAS_PAGES and HIMALAYAS_JOBS default to 3 and 60 and
are capped at 10 and 200. Both modes share a one-hour cooldown. Use environment
variables or `uv run --env-file .env --locked career-ingest`. Show the attribution
link, preserve applicationLink and never redistribute listings.

[LangSearch Web Search](https://docs.langsearch.com/api/web-search-api) is optional.
Use a free-plan key within the account allowance. Set LANGSEARCH_API_KEY in the
server environment and explicitly call `discover_job_sources` with

```json
{"action":"web","web_provider":"langsearch","role":"backend developer","region":"India"}
```

The only query variables are fixed role and region labels. Resume text, employer
history, personal skills and unrestricted user queries never go to web providers.
Search returns at most ten candidates. New ATS identifiers are checked against
public APIs within the configured budget. Other candidate URLs remain pending
manual ownership and permission review. Results do not authorize page access.
Inspect recent provenance in get_source_status. Existing Brave behavior is
unchanged. No key is needed for manual board registration.

## Connect to Codex

From the repository root in PowerShell, after uv sync, register the local stdio
server once. Skip registration if the host already has this server configured.

```powershell
codex mcp add careeragent -- uv --directory "$PWD" run --locked --extra semantic career-agent
codex mcp list
```

Alternatively, use the following section in your local Codex config.toml,
adjusting the path for your checkout. Use just one setup method.

```toml
[mcp_servers.careeragent]
command = "uv"
args = ["run", "--locked", "--extra", "semantic", "career-agent"]
cwd = 'F:\JOB AGENT\career-agent'
tool_timeout_sec = 300
```

Restart the host and check for eight tools. Try asking Codex to check source
health, call match_jobs with a synthetic profile, and retrieve indexed details
for the top three matches. Do not give it a private resume if it should stay
outside the conversation. CareerAgent needs no separate LLM API key. Codex
itself uses your existing account and its own access and usage limits.
See the [Codex MCP documentation](https://developers.openai.com/codex/mcp/).

Run all optional-feature tests with `uv run --locked --all-extras pytest -q`.
The core suite skips only tests requiring optional libraries when absent.
