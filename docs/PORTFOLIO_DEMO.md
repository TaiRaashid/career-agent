# CareerAgent | From a resume to three openings

The React path uses FastAPI and local Python services. The optional LangGraph path calls the search tools over MCP. The demonstration compares the two on identical fictional postings. The website's **For you** button runs local matching. It makes zero model calls.

## Reproduce the demo

From the repository root, install the locked dependencies, build the interface, then run the tests and comparison.

```powershell
uv sync --locked --all-extras
npm --prefix web ci
npm --prefix web run build
uv run --locked --all-extras pytest -q
uv run --locked --all-extras python scripts/portfolio_eval.py
```

For a browser demonstration without touching your jobs database, open a fresh PowerShell terminal in the same directory. These commands set a temporary index for this process only. Close this terminal after stopping the demo to restore your normal launch environment. Never run ingestion against this fixture.

```powershell
$env:CAREER_DB = Join-Path $env:TEMP ("career-demo-" + [guid]::NewGuid().ToString() + ".sqlite3")
uv run --locked --all-extras python -c "from scripts.portfolio_eval import seed; seed()"
uv run --locked --all-extras career-ui
```

Open [the web app](http://127.0.0.1:8000). In **For you**, paste the following synthetic evidence.

> Built a Python API with FastAPI and PostgreSQL.  
> Built a React dashboard to review order histories.  
> Skills: AI-assisted development

Select **Review profile**. Choose Backend, India and Internship. Choose **Find jobs for me**, bookmark an opening and inspect **Why this job?**. In **Edit inputs**, compare the same evidence with this posting.

> We use AI coding tools daily.  
> React or Next.js experience is useful.  
> Python and PostgreSQL required.  
> AI features using language models, retrieval, structured outputs and tool calling.

Expect three criteria. React satisfies an alternative, the API project covers two technologies and using an AI coding assistant does not demonstrate building retrieval or tool calling. The first line is company context.

## What the assessment does

The web checker scans eligible resume lines locally, independently of the six-excerpt model budget. Cloud approval still binds the exact previewed bodies. Only those bodies are sent. Browser-local evidence checks can therefore cite lines the model did not see. Inputs are assertions supplied by the user. Matching an action verb and skill on the same line is a heuristic, not independent verification. Review the quotations.

The parser handles simple alternatives and explicit lists. Mixed AND/OR expressions, vague requirements, qualifications, complicated negation and unusual locations still need review. The first 60 posting passages and up to 500 characters per passage are considered. Pasted experience is capped at 20,000 characters and 300 nonempty lines. Fit checks use the submitted text, not manually added ranking skills.

The index search uses bounded retrieval. The web shortlist takes up to three distinct company/title/location combinations from the top 50 scored candidates with shared skills, applying level restrictions and excluding samples. A missing listing does not imply that the employer has no openings. Unknown geographic eligibility must be confirmed. Last seen records a source observation, not publication or continuing availability.

## What the comparison showed

The fixture has three fictional profiles and 20 postings, with positive IDs specified in the script. The third profile was reserved for reporting. These are developer-authored labels. No independent human review or live model run was performed. The agent uses an in-process FastMCP client and real handlers with scripted planning. The separate stdio integration test verifies transport. Run `uv run --locked --all-extras python scripts/portfolio_eval.py --ollama` to try your configured local model for the comparisons. The initial recovery trace always remains scripted.

| Profile | Relevant in first three, rules | Relevant in first three, scripted | Rules time | Scripted time |
|---|---|---|---|---|
| Backend | 3/3 | 3/3 | 7 ms | 191 ms |
| Frontend | 3/3 | 3/3 | 5 ms | 144 ms |
| Data | 3/3 | 3/3 | 5 ms | 139 ms |

Before the fix, both paths returned posting 19, which says Python is not used. Each path scored 8/9. After excluding explicit non-use from skill overlap, both reached 9/9 with zero flagged level or location violations. This is a regression measurement on a small fixture used during development. It cannot establish general accuracy. Latency is one local run, including orchestration for the agent.

The scripted recovery trace starts with Django. Search returns zero, the graph refines once, profile matching returns six and a detail lookup verifies the top record. No fallback or generative inference is needed. These six are intermediate agent results, separate from the three-item web shortlist. Keep local search as the default until an independently labelled comparison demonstrates an advantage for model planning.
