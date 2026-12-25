# CareerAgent · Phase 1

CareerAgent exposes three read-only tools through the Model Context Protocol (MCP).
The catalog contains three fictional jobs and one fictional student. A client chooses
which tools to call. The server has no model, database, external job feed or application
submission feature.

## Install and run

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these
commands from the repository root. The project pins Python 3.12 in `.python-version`.
uv can provision the interpreter if needed.

```sh
uv sync --locked
uv run --locked career-agent
```

The second command starts the server on standard input and output (stdio). A quiet
terminal is expected. The server waits for MCP messages. Press Ctrl+C to stop it.
No API key, listening port or environment activation is required.

## Try it in MCP Inspector

Use a supported Node.js version with npx, for example Node 24.22.1 or later in the
24.x series. Check with `node --version`. See the official
[Inspector quickstart](https://modelcontextprotocol.io/docs/tools/inspector) for other versions.

Run this from the repository root. Inspector launches its own server process.

```sh
npx -y @modelcontextprotocol/inspector@latest uv run --locked career-agent
```

On Windows, use `npx.cmd` if PowerShell blocks `npx.ps1`. Open the local URL printed
by Inspector if the browser does not open automatically. Keep that URL private.
If configuring the connection by hand, select **STDIO**, set the command to `uv`
and enter `run --locked career-agent` as the arguments.

Open **Tools** and run these calls in order. Enter the example values in the tool
form or use the JSON arguments below. Leave unused optional fields unset.

| Tool | Arguments | Expected result |
| --- | --- | --- |
| `get_candidate_profile` | `{}` | Demo Candidate knows Python and prefers Remote |
| `search_jobs` | `{"query":"Python","location":"Remote"}` | One summary for job-001, Backend Engineering Intern |
| `get_job_details` | `{"job_id":"job-001"}` | The same job with its board game library description |
| `search_jobs` | `{"query":"Rust"}` | An empty jobs list |
| `get_job_details` | `{"job_id":"job-999"}` | An unknown ID tool error |

Search with `{}` to list every job. Query matches a substring in the title, company
or any skill. Location requires an exact match. Both filters ignore case and trim
surrounding whitespace. Supplied text must contain 1–200 characters after trimming.
IDs follow `job-` plus three digits. Compare `bad` with `job-999` to see the
difference between invalid input and a valid ID absent from the catalog.

For a terminal-only discovery check, run

```sh
npx -y @modelcontextprotocol/inspector@latest --cli uv run --locked career-agent --method tools/list
```

## Development checks

```sh
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The unit tests check Pydantic contracts. Integration tests use the
[FastMCP client](https://gofastmcp.com/docs/clients/client) both in memory and over
stdio. For a learning exercise, inspect the schema for `get_job_details` and compare
it to `JobId` in `models.py`. [FastMCP tools](https://gofastmcp.com/docs/servers/tools)
derive their input and output schemas from the Python annotations.
