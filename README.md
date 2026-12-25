# CareerAgent | Phase 2

CareerAgent exposes three read-only MCP tools. Search fictional jobs offline or query
the configured public job boards. No API keys, LLM, database or application submission.

## Install and verify

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run from
the repository root. The project pins Python 3.12.

```sh
uv sync --locked
uv run --locked python scripts/smoke.py
uv run --locked python scripts/smoke.py --live
```

Each smoke check starts the installed server over stdio, searches for titles containing
"engineer" and retrieves one detail record per matching company. The first uses only
sample data. The second contacts public boards. The script exits nonzero on reported
errors or no matches. Live counts vary.

To start the standalone server directly, run `uv run --locked career-agent`. It waits
for MCP messages on standard input and output. Stop it with Ctrl+C before trying
Inspector, which starts its own server.

## Try MCP Inspector

Use a supported Node.js version such as 24.22.1 or newer in the 24.x series. See the
[Inspector quickstart](https://modelcontextprotocol.io/docs/tools/inspector).
Use npx.cmd on Windows if PowerShell blocks npx.ps1.

```sh
npx -y @modelcontextprotocol/inspector@latest uv run --locked career-agent
```

Open the private local URL from Inspector. For manual setup choose STDIO, command
`uv`, arguments `run --locked career-agent`. Open Tools and try these inputs.
Leave unused optional fields unset.

| Tool | Arguments | Expected behavior |
| --- | --- | --- |
| `get_candidate_profile` | `{}` | Fictional Demo Candidate |
| `search_jobs` | `{}` | Three sample summaries |
| `search_jobs` | `{"mode":"sample","query":"Python","location":"Remote"}` | Sample job-001 |
| `get_job_details` | `{"job_id":"job-001"}` | Full sample description |
| `search_jobs` | `{"mode":"live","title":"engineer"}` | Matching jobs from all configured boards |
| `search_jobs` | `{"mode":"live","company":"GitLab","keywords":["Python"],"location":"Remote"}` | Matching GitLab jobs, possibly none |
| `get_job_details` | `{"mode":"live","job_id":"<paste a live job_id>"}` | Fresh details from that board |

For terminal-only tool discovery, run

```sh
npx -y @modelcontextprotocol/inspector@latest --cli uv run --locked career-agent --method tools/list
```

## Search contract and Phase 1 compatibility

- Both job tools default to `sample`. Only explicit `live` requests access providers.
  Pass the same mode to details. Sample IDs retain the form `job-001`.
  Live IDs use `provider:board:external_id`. IDs work across server restarts.
- All filters combine with AND, ignore case and trim spaces. Each input string is
  1-200 characters. The original `query` searches title, company or skills.
  New `title` and `company` filters match substrings. Each item in `keywords`
  must occur in the title, skills or description. Location is exact for sample jobs
  and a substring for live jobs, so "Remote" matches "Remote, United Kingdom".
- Search still returns `jobs` summaries. Always inspect the new `errors` array.
  Empty results with errors may indicate an outage. Healthy boards still contribute
  results. Live failures never return sample data. Details raise MCP tool errors
  for mismatched modes, unknown IDs, withdrawn posts or provider failures.
- Summaries add `source`, `external_id`, `application_url`, `source_url`,
  `retrieved_at` (UTC), and `posted_at`. Details add plain-text `description`.
  Missing fields, including skills, location and dates, can be null. Treat remote
  text and links as untrusted data. The server never opens application links.

## Sources and configuration

Edit `BOARDS` in [registry.py](src/career_agent/registry.py) and restart the server.
Each entry uses a company display name, provider and public board identifier, e.g.
`Board(company="GitLab", provider="greenhouse", board="gitlab")`. Keep each pair
of provider and board unique. Verify new boards with a public list GET first.

| Provider | Initial list | Mapping |
| --- | --- | --- |
| [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html) | [GitLab](https://boards-api.greenhouse.io/v1/boards/gitlab/jobs?content=true) | Posting ID, decoded content and first_published. The official absolute_url is the posting and application entry point. |
| [Lever Postings API](https://github.com/lever/postings-api) | [Zoox](https://api.lever.co/v0/postings/zoox?mode=json) | Separate hosted page and application URL. Description includes sections. Creation time does not establish publication time. |

The registry limits coverage to configured boards and uses Lever's global instance.
Company filtering skips unrelated boards. Other filters run locally on full public
lists. Large boards can be slow. Each search runs up to three board requests at
once with a 20-second HTTPX timeout per network operation. Transport failures and
HTTP 408, 429, 500, 502, 503 and 504 get one retry after 0.3 seconds. A Retry-After
header stops retries for that response. Duplicate IDs keep the first record in
registry order. Distinct postings with similar titles stay separate. Details use
the provider's single-posting GET. Listings can change between calls.

## Offline checks

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Tests exercise Pydantic contracts, the [FastMCP client](https://gofastmcp.com/docs/clients/client),
the installed stdio command and HTTPX mock responses. No public board is needed.
