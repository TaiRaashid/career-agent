# CareerAgent | Portfolio release requirements

**Decision proposal · 1 January 2027** · [System design](SYSTEM_DESIGN.md)

## One problem to solve

A student has a resume, limited time and hundreds of openings. Which three roles deserve attention, what work can they point to, and what should they check before applying?

**Release goal** — On a personal laptop, turn one reviewed resume and a few preferences into a shortlist of up to three distinct jobs. Explain each choice with the employer's words and specific resume evidence. Let the student open the original posting and decide.

The product is a job-search assistant. Its MCP server lets another AI client use the same job tools. The portfolio targets junior backend and applied AI engineering roles.

## Current baseline

At commit `6801df7`, React can search an existing index and compare one job with supplied experience. Streamlit already has resume matching and an agent that calls MCP tools. The React workflow does not yet connect these steps. A real test counted company marketing as a match and accepted “AI-Assisted Development” as evidence of building LLM features. Treat the current fit report as experimental.

## Required for the release

| ID | User action | Observable acceptance test |
|---|---|---|
| R1 | Paste a resume or upload a text PDF or DOCX. Review skills, target role, level and location. | I can correct the extracted profile before searching. A scanned file gives a useful paste-text alternative. No real resume is required for the demo. |
| R2 | Choose **Find jobs for me**. | I receive zero to three distinct indexed roles with employer, location, source, last checked time and original links where available. An explicit location or level conflict excludes the role. Unknowns appear as questions. Never pad results with fictional jobs. |
| R3 | Inspect **Why this job?** | Each highlighted match pairs a quoted requirement with a resume excerpt. The UI separates demonstrated work, skill mentions, related work, missing evidence and explicit conflicts. It shows one concrete next step. No calculated hiring probability. |
| R4 | Check a job I found elsewhere. | Pasting a posting uses the same assessment as an indexed role, even with an empty index. It never treats employer background as a candidate qualification. |
| R5 | Understand coverage. | Show the index count and refresh status. An empty index explains how to fetch configured boards. A failed source is distinguishable from zero results. A cached posting is never labelled live without a fresh check. |
| R6 | Optionally try agent search. | In an existing agent client, demonstrate one search with insufficient results, a revised query and a bounded stop. Show tool names, counts, elapsed time and fallback. Keep hard filters intact. The React release can link to instructions for this demonstration. |
| R7 | Control data and cost. | The core workflow works without API keys. Cloud use stays off by default. Each approved fit request shows its exact outgoing content and destination. Changes invalidate approval. No resume text in search-provider queries, logs or the repository. |

## Regression cases from a real review

| Employer text | Candidate evidence | Expected |
|---|---|---|
| We use AI coding tools daily | Any | Employer context. Omit from qualification counts. |
| Build LLM features with retrieval and tool calling | AI-assisted development | Insufficient evidence. Ask for a project showing retrieval and tool use. |
| React or Next.js is useful | Built a React dashboard | Preferred alternative met. No Next.js gap. |
| Python and PostgreSQL required | Built a Python API | Partial. Ask about PostgreSQL. |
| Node.js required | Implemented an Express API in Node.js near the end of a long resume | Cite the actual line even when that line was outside the model preview. |
| Must be enrolled | No enrollment information | Ask for confirmation. Never infer eligibility. |

## Definition of done

- Run all six regression cases, the existing suite and a clean-install demo with synthetic data. Publish exact commands and results.
- Freeze a small evaluation set before tuning. Use three fictional profiles and 20 realistic postings. Manually label each pair for relevance and record disagreements or ambiguity. Keep at least one profile out of tuning.
- Compare rules-only and agent search on identical inputs. Report relevant jobs in the top three, false direct matches, hard-filter violations, latency and model calls. Show raw counts and one failure. Require zero hard-filter violations and zero false direct matches on the six regression cases. Keep the faster baseline as default unless the agent earns its cost.
- Record a two-minute walkthrough. Show a shortlist, one evidence pair, one rejected claim and one MCP trace. A reviewer should be able to reproduce the example without credentials.
- Stop when these pass. A new user can run the demo, explain a result and follow a job link.

## Parked until after release

No new crawlers, search providers, schedulers, model providers, vector database, accounts, desktop installer, automatic submissions or further dashboard redesign. Keep existing drafting, tracking and evaluation tools available outside the main demo. Leave repository visibility and licensing decisions separate.
