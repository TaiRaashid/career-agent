# Phase 10A | Synthetic model evaluation

Production defaults stay local. No new dependency, model installation or API
registration is required. No account or billing changes are performed.

## Start in PowerShell

```powershell
Set-Location 'H:\JOB AGENT\career-agent'
git switch feat/phase-10a-model-evaluation
uv sync --locked --all-extras
uv lock --check
git check-ignore .env
git ls-files -- .env
uv run --locked --all-extras python -m career_agent.llm list
uv run --locked --all-extras python -m career_agent.llm run --split dev
uv run --locked --all-extras python -m career_agent.llm run --split holdout
uv run --locked --all-extras python -m career_agent.llm usage
```

The first Git check should name the ignored file and the second should
return nothing. Never print the file. Leave GROQ_API_KEY and GEMINI_API_KEY
unset for offline use. To opt in, use a local ignored .env with your
free-tier credentials. Verify billing status and dashboard balances yourself
before enabling cloud tests. The API cannot certify an account's billing tier.
Do not enable billing, enable paid overages or rotate credentials.

```powershell
uv run --locked --all-extras --env-file .env python -m career_agent.llm list
uv run --locked --all-extras --env-file .env python -m career_agent.llm verify --cloud-public
uv run --locked --all-extras --env-file .env streamlit run app.py
```

List shows boolean credential configuration, allowed IDs and limit tuples.
Verify queries model catalogs. A listed model can still fail inference.
AI evaluation in Streamlit only offers development fixtures. Select up to
three models, check cloud consent if needed and click Compare. Inspect
structured results, elapsed seconds, usage, citation and unsupported flags.
A page refresh does not start inference.

## Reproduce the experiment

Run only when quota is available. In particular the original run leaves
little capacity under the 20 per model guard for three models. Allow rolling
windows to clear. Ollama must already serve the local tag.

```powershell
uv run --locked --all-extras python -m career_agent.llm run --live --model qwen3.5:2b --split screen
uv run --locked --all-extras python -m career_agent.llm run --model rules --split screen
uv run --locked --all-extras python -m career_agent.llm run --model rules --split holdout --limit 10

$screen = @('openai/gpt-oss-120b','openai/gpt-oss-20b','qwen/qwen3.8-27b','gemini-3.1-flash-lite','gemini-3.5-flash-lite','gemma-4-31b-it')
$finalists = @('qwen/qwen3.8-27b','openai/gpt-oss-120b','gemini-3.5-flash-lite')
New-Item -ItemType Directory -Force .cache | Out-Null
foreach ($model in $screen) {
    $file = '.cache/screen-' + $model.Replace('/','-') + '.json'
    uv run --locked --all-extras --env-file .env python -m career_agent.llm run --cloud-public --live --model $model --split screen --limit 8 --output 512 --export $file
}
foreach ($model in $finalists) {
    $file = '.cache/holdout-' + $model.Replace('/','-') + '.json'
    uv run --locked --all-extras --env-file .env python -m career_agent.llm run --cloud-public --live --model $model --split holdout --limit 10 --tokens 150000 --export $file
}
```

These quality commands omit the original separate inference smoke probe.
The original probe asked for source coverage using a synthetic plan task.
Run filters include repeatable --task (intent, requirements, skill, bullet,
answer, plan, adversarial), --provider (rules, mock, ollama, groq, google)
and --model. Cloud runs require specific IDs and both flags. --limit caps
rows across the invocation in inventory order. Use one invocation per model
for matched sizes. --export requires a new .json file and omits messages
and generated answers. Use the UI for transient comparisons.
Runs stop a cloud model on service failure. During measurement the remaining
Google cases were continued separately, with no resampling of failed cases.

## Contracts and trust

The llm package isolates model experiments from search, ranking, MCP and
application preparation. The existing production LangChain Ollama interface
is unchanged. HTTPX reuses one asynchronous client per comparison, disables
redirects and environment proxies, uses fixed hosts and explicit timeouts.
The experimental Ollama adapter verifies the installed tag at loopback
port 11434, rejects remote metadata, disables thinking and uses 4096 context.
Run comparisons serially on small CPUs.

Request carries typed role messages, task, model, privacy, timeout, temperature
and output budget. The task selects a fixed Pydantic schema. Groq uses strict
JSON Schema, Gemini uses responseJsonSchema and minimal thinking, Gemma uses
a JSON instruction and Ollama uses format. Every result is parsed and validated
locally. Result records the requested and reported model, task, time, token
counts, finish state, JSON and schema validity, error, retry and fallback.
The parsed value is excluded from serialization. Provider response bodies,
headers and transport exceptions never serve as user-facing error messages.

- LOCAL_ONLY rejects cloud calls and catalog lookups by default.
- CLOUD_PUBLIC allows explicitly classified public information and synthetic
  requests. Both user interfaces construct synthetic cases only.
- CLOUD_APPROVED additionally requires privacy=redacted and a SHA-256 review
  fingerprint over the exact request, including model. A trusted host must
  present the redacted text and obtain consent before supplying approval(req)
  as reviewed. Changing the model or text invalidates the fingerprint. This
  library boundary does not perform redaction or prove human consent. It is
  unavailable from the CLI and UI. Private classifications always fail closed.

No cloud model receives tools or access to stores. Tool predictions are scored
only. Caller classification is trusted. Never assign synthetic or public to
real private data. User-facing quality runs disable retry and fallback. Library
callers may allow one transient server retry with independent reservation, or
explicit one-way fallback to the local model. No automatic escalation or
cloud-to-cloud routing is implemented.

## Usage

The ledger lives in %LOCALAPPDATA%\CareerAgent\llm.sqlite3. A BEGIN IMMEDIATE
transaction checks rolling 60-second and 24-hour windows before each inference.
The initial token reservation uses UTF-8 serialized request bytes plus output
budget, a conservative proxy rather than provider tokenization. Reported
counts replace estimates. Missing usage and interrupted calls retain reservations.
Google output uses total minus prompt tokens including any reported thinking.
No raw input, answer, credential or custom exception belongs in telemetry.

| Models | RPM | RPD | TPM | TPD |
|---|---:|---:|---:|---:|
| Groq three listed models | 10 | 100 | 8,000 | 200,000 |
| Gemini Flash Lite 3.1 and 3.5 | 15 | 500 | 250,000 | unspecified |
| Gemma 4 31B and 26B | 30 | 14,400 | 16,000 | unspecified |
| Gemini 3.8 Flash | 5 | 20 | 250,000 | blocked from inference |

These are user-reported ceilings. Ledger(limits=...) accepts lower per-model
tuples in table order. Zero default TPD means no provider value supplied.
--requests, --per-model and --tokens apply to rolling cloud use across runs.
Defaults are 100 requests total, 20 per model and 150,000 tokens. Request
ceilings cannot be raised above 100/20. Catalog GETs are separate. Usage
reports include per-minute and daily counts and separate unconfirmed estimates.
Other clients, shared account limits and provider reset boundaries are not
visible to this ledger. The server is authoritative.

Respect Retry-After and remaining capacity. The batch runner can wait once
for a minute window. Authentication, permission, billing or recognized daily
exhaustion blocks the model for 24 hours. Other 429 responses trigger cooldown.
Do not retry a rejected model by switching keys. For invalid JSON, truncation
or an unexpected model ID, inspect the sanitized status and review the
supported schema or budget before any new run.

Provider references include [Groq models](https://console.groq.com/docs/models),
[structured outputs](https://console.groq.com/docs/structured-outputs),
[rate limits](https://console.groq.com/docs/rate-limits),
[Google models](https://ai.google.dev/gemini-api/docs/models),
[model listing](https://ai.google.dev/api/models) and
[structured output](https://ai.google.dev/gemini-api/docs/structured-output).
See [the measured comparison](BENCHMARK10A.md) for scoring, manual review and limits.

## Offline verification

```powershell
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
$env:UV_PROJECT_ENVIRONMENT = Join-Path $env:TEMP 'career-phase10a-base'
uv run --locked --exact pytest -q -p no:cacheprovider
Remove-Item Env:UV_PROJECT_ENVIRONMENT
```
