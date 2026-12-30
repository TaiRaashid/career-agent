# Developing CareerAgent

Start with the [fictional job demo](README.md) and a clean feature branch.
Keep examples synthetic and remove private paths and credentials from reports.
Do not upload job databases, model weights, resumes, API responses or .env files.

## Choose an extension point

- **Another local model** — Set CAREER_AGENT_MODEL and use the catalog check
  in the README. No source edits are needed for a compatible installed model.
- **New employer** — Test one permitted board using the import workflow in
  [the discovery guide](PHASE9.md). Include the official board link and region.
- **New provider** — Start with the job source interface in
  `src/career_agent/sources.py`. Add mocked responses for a posting, an empty
  board and a failed refresh. Keep partial results distinct from closures.
- **Model provider** — Review `llm/base.py`, `llm/router.py` and `llm/quotas.py`
  under `src/career_agent`. Specify allowed hosts, credential isolation,
  task support and failure modes. Keep private inputs local by default.
- **Matching improvement** — Include a fictional counterexample and expected
  job and evidence passages. Keep existing holdout labels unchanged.

## Check the change

Use a disposable checkout with no personal databases or cloud credentials.

```sh
uv sync --locked --all-extras
uv run --locked --all-extras pytest -q
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
```

Explain the user-visible outcome, how to reproduce it and any trade-offs.
Report live measurements separately from mocked tests. Include an example
of what happens when a model, credential or network connection is unavailable.
