# CareerAgent | System design

**Design proposal · 1 January 2027** · [Release requirements](REQUIREMENTS.md) · [Implementation detail](../ARCHITECTURE.md)

## What runs today

CareerAgent is a local Python application with two interfaces to its job data. The browser sends HTTP requests to FastAPI. An agent uses the Model Context Protocol (MCP) to discover and call typed tools. Both reuse Python code and SQLite. The browser works even when no model is running.

```mermaid
flowchart TD
    Boards["Configured employer boards and feeds"] --> Ingest["Manual ingestion"]
    Ingest --> DB[("Local SQLite job index")]
    React["React workspace"] --> API["FastAPI on loopback"]
    API --> Search["Indexed search and details"]
    API --> Fit["Single-job fit check"]
    Fit --> Evidence["Temporary resume evidence"]
    Fit -. "optional" .-> Model["Local model or approved cloud review"]
    UI["Streamlit Agent Mode"] --> Graph["LangGraph planner"]
    Graph --> Gate["Restricted MCP client"]
    Gate --> Server["FastMCP via stdio"]
    Server --> Search
    Server --> Rank["Profile matching"]
    Search --> DB
    Rank --> DB
```

### Why MCP exists

A model cannot inspect the local index by itself. A client discovers the tool names and argument schemas, asks for a specific operation and receives structured records. For example, it can call `search_jobs` with `{"mode":"indexed","query":"backend","limit":5}`, then pass returned IDs to `match_jobs` and request details for a shortlisted ID. The client can reuse these tools without writing SQL or understanding every job board.

The main server exposes eight tools. The built-in agent permits only `get_source_status`, `process_resume`, `search_jobs`, `match_jobs` and `get_job_details`. It restricts search and details to indexed mode. The other three tools cover the sample profile, discovery and refresh. Another client connected directly to the full server does not inherit the agent's restrictions. The separate drafting server is outside this demo.

| Component | Read first | Responsibility |
|---|---|---|
| Browser | [main.tsx](../web/main.tsx), [web.py](../src/career_agent/web.py) | Inputs, job search, comparison and consent |
| Job data | [ingestion.py](../src/career_agent/ingestion.py), [storage.py](../src/career_agent/storage.py) | Normalize, deduplicate, retain source metadata and search via SQLite FTS5 |
| Relevance | [profile.py](../src/career_agent/profile.py), [matching.py](../src/career_agent/matching.py) | Extract skills and rank jobs against a reviewed profile |
| Agent | [agent.py](../src/career_agent/agent.py), [agent_tools.py](../src/career_agent/agent_tools.py), [server.py](../src/career_agent/server.py) | Choose searches, validate calls, observe results and stop |
| Assessment | [fit.py](../src/career_agent/fit.py) | Interpret one posting and resolve candidate evidence |

## What changes for the portfolio release

**Keep one Python codebase and one local index.** Build one shared shortlist operation used by the browser and reusable from the existing tools. Avoid a second scoring engine. Keep simple browser actions independent of the agent.

1. **Review.** Reuse the existing document parser. Add a proposed `POST /api/profile` for editable skills, role, location and level. Retain original excerpts and stable line identifiers for the session. An extracted skill is a suggestion.
2. **Retrieve.** Add a proposed `POST /api/shortlist` taking reviewed preferences and experience. Reuse the matching service on active indexed jobs. Apply explicit exclusions, deduplicate and rank. Return at most three records. Show the number searched and reasons for an empty result.
3. **Explain.** Reuse `POST /api/check` for a selected result or pasted job. Separate employer background, duties, required qualifications and preferences. Represent alternatives as OR groups and cumulative requirements as AND groups. Preserve the original sentence.
4. **Verify.** Search the entire supplied resume locally for each requirement. Distinguish a keyword mention from project evidence. A bounded model preview must never shrink the local evidence available to the validator. Validate the source text and the relationship separately. Unknowns stay unknown.
5. **Act.** Show one supported strength, a gap or question, and the official posting link. A person decides whether to apply. Keep raw model proposals in optional diagnostics.

### Example output contract for one requirement

```json
{
  "requirement": "React or Next.js experience is useful.",
  "priority": "preferred",
  "any_of": ["React", "Next.js"],
  "assessment": "demonstrated",
  "evidence": [{"line": 12, "quote": "Built a React dashboard for attendance."}],
  "explanation": "The dashboard demonstrates React, one of the two accepted options.",
  "next_step": "Be ready to explain how the dashboard handled API failures."
}
```

This is an illustrative target response. Both quotes must resolve to the actual inputs. The interview suggestion is advice, never a claim about the candidate.

### Where the agent earns its place

If a search for “backend intern” yields too few results, the planner may try “software engineering internship” and inspect the resulting titles. It cannot drop a location restriction, invent an ID or refresh the internet index. Stop when coverage is sufficient, a query repeats or the configured budget expires. Fall back to local matching on model failure and report it. Compare the outcome with the same query run by the baseline.

### Data boundaries and recovery

| Event | Expected behavior |
|---|---|
| Empty index | Offer pasted-job review immediately. Explain that the user can populate the index with `uv run --locked --extra web career-ingest`. This contacts configured sources. |
| Board fails | Preserve the last successful snapshot and display its age. Respect provider limits. |
| Local model missing or quota exhausted | Continue with local checks and identify the fallback. |
| Cloud requested | Keep credentials in the user's environment. Use the existing opt-in request preview, one-use approval and quota ledger. Never silently switch providers. |
| Malicious text inside a posting | Treat it as data. Model output cannot expand tool permissions or authorize side effects. |
| Tab closed | Discard session inputs and temporary shortlist. The local jobs database and usage metadata may persist. |

## Build order and demo

1. Turn the six [regression cases](REQUIREMENTS.md) into failing tests and fix the evidence assessment first.
2. Connect the existing matcher to the React profile review and shortlist. Reuse the current index and manual refresh path.
3. Record a reproducible example with and without the agent. Show the tool trace, compare results and stop at the release criteria.

No new infrastructure is needed. The most useful interview question is whether the model found a relevant opportunity that the simpler approach missed, and how much extra time that took.
