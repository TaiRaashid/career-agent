# Discovery and indexing

## Structured shortlist

Pasted jobs and indexed descriptions use the same local section parser. It
retains original line references, section, priority and alternatives. Explicit
wording can override a heading. Mixed conjunctions may require manual review.
Headings and formatting matter. An unrecognized heading, an incomplete skill
vocabulary or truncated text can hide a match. Preserve the source for review.

SQLite stores derived job structure by posting ID, description digest and
parser version. Increment the version after changing interpretation. Ingestion
refreshes changed descriptions. Offline backfill processes 50 rows per transaction.
The shared cache contains no candidate evidence.

The web shortlist starts with up to 50 ranked matches. After filters and
deduplication, at most 20 enter section comparison. A reviewed skill must
overlap a relevant passage for postings with parsed content. The initial
retrieval can still miss good jobs. MCP callers opt in with `structured=true`
on `match_jobs`. A profile without original project lines supplies less proof.

For scored technical criteria, mandatory, unspecified and preferred passages
have weights 4, 2 and 1. Direct, partial and transferable evidence earn 1, 0.55
and 0.3 of the weight. The ordering uses 65% of the original score plus
35 times weighted coverage. Optional local MiniLM adds up to five points
using the best nonnegative similarity between a job summary and a resume
example. Similarity never proves a skill. These heuristics are not probabilities.

A model may reorder the final three using up to two excerpt pairs per opening.
Only a complete permutation is accepted. No model generates job IDs or rewrites
the evidence. Inspect cloud previews because automatic redaction can miss details.

### Reproduce offline

```sh
uv run --locked --all-extras python scripts/structure_eval.py
uv run --locked --all-extras python scripts/portfolio_eval.py
```

In a targeted six-posting fixture with misleading Python mentions, the original
top three included one relevant role and structured ranking returned three.
Both approaches found nine relevant slots across three profiles in the portfolio
fixture. These synthetic checks test specific failure modes. They do not
estimate real-world accuracy or demonstrate that a model improves ranking.

## Phase 10B search and candidate fit

```mermaid
flowchart TD
    Goal[User goal] --> Intent[Local SearchIntent and user review]
    Intent --> LangGraph[Existing bounded LangGraph]
    LangGraph --> Choice{Planner choice}
    Choice --> Local[Deterministic or local Ollama]
    Choice -->|Consent and public filters only| Public[Groq or Gemini structured strategy]
    Public --> Validate[Local action validation]
    Local --> Validate
    Validate --> MCP[Restricted MCP client]
    MCP --> Indexed[Verified job records]
    Indexed -->|Aggregate outcomes| LangGraph
    Indexed --> Selection[Explicit job selection]
    Paste[Unverified pasted vacancy] --> Selection
    Selection --> Lines[Numbered job passages]
    Lines --> Retrieve[Local BM25 and optional MiniLM]
    Verified[Verified evidence and reviewed profile] --> Retrieve
    Retrieve --> Preview[Redacted bounded request preview]
    Preview -->|Exact approval| Router[Phase 10A router and ledger]
    Router --> Checks[Local citation and classification checks]
    Retrieve --> Checks
    Checks --> Advice[Advisory fit report]
    Advice -->|Active indexed ID only| Prep[Local Phase 8 approval workflow]
```

Cloud planners return proposals. Only LangGraph dispatches validated indexed
calls. Feedback excludes job bodies, candidate facts and journal contents.
Fit uses the shared Phase 8 clause parser. Model results select numbered
passages, relationship proposals, evidence pointers and interview focus.
Local code resolves the actual text, validates evidence and applies hard
conflicts. Neither model inserts facts into a draft. See [Phase 10B](PHASE10B.md).

## Phase 10A model evaluation

```mermaid
flowchart TD
    CLI[CLI or evaluation page] --> Synthetic[Built-in synthetic tasks]
    Synthetic --> Request[Typed messages and task schema]
    Request --> Policy{Explicit provider and privacy policy}
    Policy --> Offline[Rules or mock]
    Policy --> Local[Loopback Ollama]
    Policy -->|Cloud opt-in| Reserve[Atomic quota reservation]
    Policy --> Deny[Sanitized failure]
    Reserve --> API[Fixed Groq or Google endpoint]
    API --> Ledger[(Usage and cooldowns)]
    Local --> Ledger
    API --> Validate[Local JSON and Pydantic validation]
    Local --> Validate
    Offline --> Validate
    Validate --> Score[Independent labels and claim flags]
    Score --> Report[Sanitized metrics and human review]
```

Only the model adapter handles credentials. A reviewed redacted request can
be bound to a specific payload via the library API. The Phase 10A evaluation
page uses synthetic inputs only. A planning prediction has no execution authority.
The synthetic benchmark stays isolated. Phase 10B reuses the transport and
policy layer for separately authorized workflows. The production LangChain
draft adapter remains independent.

## Phase 9 discovery and personal journal

```mermaid
flowchart TD
    Manual[Explicit CLI or opt-in Windows task] --> Due[Due sources and reservations]
    Due --> Public[Public provider adapters]
    CSV[Explicit registry import] --> Verify[Verify public board and record origin]
    Verify --> Index
    Public --> Index[(Jobs, FTS, observations and run changes)]
    Index --> Matching[Existing deterministic matching]
    Index --> MCP[Existing five read-only agent capabilities]
    MCP --> Graph[Search LangGraph]
    Graph --> Hard[Local eligibility and duplicate checks]
    Matching --> Hard
    Click[User actions only] --> Journal[(Temporary or local private journal)]
    Journal --> Filters[Local preferences and bounded feedback]
    Filters --> Hard
    Filters --> Rank[Optional reranking]
    Hard --> Rank
    Rank --> Daily[Daily dashboard]
    Journal --> Tracker[Manual tracker and CSV]
    Daily --> Prep[Phase 8 review and preparation]
    Tracker --> Prep
```

The search graph uses an authorized in-process snapshot in observation and
recommendation nodes. The planner has no journal tool. The tracker passes a
job selection to the preparation page, which resolves the active record again.
See [Phase 9](PHASE9.md) for storage semantics and benchmark constraints.

## Phase 8 application preparation

```mermaid
flowchart TD
    Input[Text, PDF, DOCX or manual entry] --> Sections[Section records and stable IDs]
    Sections --> Review[User verification]
    Review --> Evidence[(Private SQLite in memory or opt-in local file)]
    Evidence --> Lex[FTS5 BM25]
    Evidence --> Cache[Content hash and version cache]
    Cache --> Vector[CPU MiniLM and NumPy cosine]
    Jobs[(Job index)] --> Validate[Validate active selected ID]
    Validate --> Gate[Validate evidence and question]
    Gate --> Requirements[Extract requirements]
    Requirements --> Retrieve[Evidence retrieval]
    Lex --> Retrieve
    Vector --> Retrieve
    Retrieve --> Select[Select bounded context]
    Select --> Generate[Local Ollama structured proposal]
    Generate --> Check[Check references and exact wording]
    Check -->|one revision| Generate
    Check --> Human[Review and edit]
    Human -->|approve exact version| Export[Markdown or DOCX]
    Human --> Discard
```

This graph is separate from job search. The search agent still discovers
the same eight tools and retains its five read-only capabilities. The
application MCP process accepts caller-confirmed excerpts in memory and
cannot open the saved library. It requires a startup flag for generation.
See [PHASE8.md](PHASE8.md) for privacy, validation and measurement details.

## Phase 7.1 search and refinement

```mermaid
flowchart TD
    Goal --> Intent[SearchIntent preview and user edits]
    Intent --> Validate[Validate profile and constraints]
    Validate --> Status[Source coverage via MCP]
    Status --> Strategy[Schema or native action]
    Status -->|deterministic| Match
    Strategy -->|hybrid retry| Native[Native action]
    Native --> Plan
    Strategy --> Plan[Validate and expand query]
    Plan --> Search[Indexed MCP search]
    Search --> Pages[Interleave BM25 rankings and deduplicate IDs]
    Pages --> Match[MCP match_jobs]
    Plan -->|profile action or fallback| Match
    Match --> Filter[Enforce original hard filters]
    Filter --> Coverage
    Coverage -->|next offset within budget| Search
    Coverage -->|sparse, counts and reasons| Strategy
    Coverage -->|empty after keyword searches| Match
    Coverage -->|finish| Results[Prefer evidence and diversify employers]
```

The existing graph routes through select_tool and validate_arguments on
each dispatch. The diagram abbreviates those shared nodes. The planner
receives only the goal, prior query summaries, aggregate rejection counts
and budget information. Neither applicant facts nor job text enter planning.
The UI holds editable filters and detailed passes in memory. SQLite persists
reason codes and sanitized counters. See [Phase 7.1](PHASE71.md).

## Phase 7 control flow

```mermaid
flowchart TD
    UI[Streamlit Agent Mode] --> G[Receive goal]
    G -->|reviewed profile| V[Validate candidate]
    G -->|authorized text| T[Select tool]
    V --> I[Interpret intent]
    I -->|coverage| T
    S[Strategy via local ChatOllama] --> T
    T --> A[Validate arguments and budget]
    A --> M[Execute MCP via stdio]
    M <--> F[FastMCP and SQLite index]
    M --> O[Observe typed results]
    O -->|profile| V
    O -->|source status| S
    O -->|search page| T
    O -->|matches or empty page| C[Evaluate coverage]
    C -->|sparse| R[Refine] --> S
    C -->|top detail or deterministic recovery| T
    C --> D[Rank stored evidence]
    O -->|detail| D
    D --> E[Finish]
    V -->|conflict| E
    A -->|denied| E
```

Each run compiles an isolated StateGraph. Conditional edges use the returned
route. The model sees the goal, earlier actions and eligible count. It can
choose a keyword page or broad profile matching. Python owns the actual
arguments, IDs, profile, score, geographic checks, deduplication and limits.
The client discovers eight schemas and retains five. All indexed operations
share one FastMCP subprocess per run. Optional match_jobs.job_ids restricts
ranking to 1–100 visible IDs from search, mutually exclusive with exhaustive.
The original call signature remains usable. The same scorer handles both paths.

Private state stays in memory. Every node appends a redacted progress
checkpoint to a separate local SQLite file. The UI worker publishes events
through a queue. Cancellation interrupts its asyncio task and exits the MCP
context. See [PHASE7.md](PHASE7.md) for budgets and failure behavior.

## Data flow

```text
discover_job_sources -> catalog.py -> verified boards -> SQLite sources
                              |----> LangSearch -> candidates + verified ATS boards
                              |----> Brave URL suggestions (no automatic fetch)
                              |----> pages.py -> authorized JSON-LD snapshots
refresh_job_index -> ingestion.py -> sources.py (company boards)
                                  -> feeds.py   (query feeds)
                                  -> normalized Job -> storage.py -> SQLite + FTS5
search_jobs / get_job_details -> sample, indexed read or direct board read
get_source_status -> SQLite sources, runs, errors, active counts
```

The sample profile remains fictional. `process_resume` and the local Streamlit
app use profile.py to extract reviewable evidence. `match_jobs` calls matching.py
against the local index. No search provider receives the parsed profile.

## Contracts and lifecycle

- The async JobSource protocol supports sample and employer board fetches. A Board
  consists of a provider, validated slug and display name. Seeds in boards.csv
  bootstrap the database. Runtime changes happen through catalog operations.
  QuerySource accepts a curated role and region. WebSearch returns suggestions.
- Jobs have stable IDs derived from provider, board and external ID. Feed IDs use
  a digest of the provider identifier. Career metadata uses the page and posting
  identifier or URL. Preserve raw external IDs where present. Never fill missing
  skills, dates or locations from guesses. Keep source and application links distinct.
- SQLite uses WAL, a schema version, transactions per source, freshness and identity
  indexes and FTS5. Each complete snapshot removes missing rows for that source.
  Partial batches update valid rows and retain unmatched older data. Failures never
  erase a healthy snapshot. Check success timestamps, especially after outages.
  A feed stores its most recent query window. Changing the role replaces that window.
- The active view excludes disabled and expired rows. Ingestion removes expired
  rows physically. The visible view selects one stable ID per exact normalized
  non-root application URL, falling back to source URL or job ID. Query strings
  remain significant. This intentionally misses some syndicated duplicates.
  Individual provider records remain available by ID. Aggregate duplicate counts
  are active records minus distinct identities, not a count of repeat refreshes.
- Indexed search uses quoted FTS5 terms and bound parameters. Order is newest
  retrieval first with job ID as a tie breaker. Refreshes can move page boundaries.
  One local process is the intended deployment. Network work is asynchronous,
  SQLite writes and HTML parsing are synchronous and bounded by source batches.
  There is no automatic scheduler. A null finish time indicates an interrupted
  or ongoing run.

## Public interfaces and usage

| Source | API and behavior |
| --- | --- |
| [SmartRecruiters](https://developers.smartrecruiters.com/docs/endpoints) | Public company postings filtered to India. Fetch details for the first SMART_WINDOW listings (default 5, maximum 20). Keep postingUrl and applyUrl. This is a rolling window. |
| [Jobicy](https://jobicy.com/jobs-rss-feed) | Public engineering feed, first 100, hourly cooldown. Credit Jobicy and send applications to the exact listing link. No commercial key. |
| [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) | Public first page, hourly cooldown. Credit Arbeitnow and retain the supplied job link. Creation time does not establish publication. |
| [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) | Programming RSS, up to 100 items, hourly cooldown. Parse XML with DTDs disabled. Preserve attributed links including query strings. |
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | Public job list with content and single-posting GET. Decode HTML. Preserve first_published and absolute_url. |
| [Lever](https://github.com/lever/postings-api) | Global public postings in JSON and individual GET. Preserve hostedUrl and applyUrl. Creation time is not a publication date. |
| [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | Public board GET. Only isListed=true appears. Use publishedAt. Details filter the board. |
| [Himalayas](https://himalayas.app/api) | Bounded role and country pages or browse cursors. Preserve applicationLink and show the Himalayas attribution link. Use guid and expiryDate. pubDate is the update date. Follow [API terms, clause 113](https://himalayas.app/terms). |
| [Remotive](https://github.com/remotive-com/remote-jobs-api) | Software-development category, up to 100 results. Public postings are delayed. Show Remotive by name and link to the supplied job URL. No signup gate or downstream job board redistribution. |
| [Jooble](https://help.jooble.org/en/support/solutions/articles/60001448238) | Optional authorized search POST with keywords and location, first page. Use the country permitted by the API key. |
| [Adzuna](https://developer.adzuna.com/docs/search) | Optional first 20 results with keyword and country. Keep the redirect link. Personal use only here. Review [plan and attribution rules](https://developer.adzuna.com/docs/terms_of_service) before any other use. |
| [Brave](https://api-dashboard.search.brave.com/documentation/services/web-search) | Optional subscription-token search. Ten candidate URLs. Do not persist raw search results or grant crawl permission from search results. |

Never forward feed data to external job boards, aggregators, training services or
other publishing channels. Display source attribution and links whenever showing
listings. The server never follows apply links. Check provider licenses before
changing distribution. Only supply credentials in the local process environment.

## Resource limits

Default concurrency is three per refresh, capped at six. Board and feed HTTPX calls
have 20-second operation timeouts and per-host request starts spaced one second
apart in this process. Refresh budgets 90 seconds per source. Transient transport
errors and HTTP 408, 429, 500, 502, 503 and 504 receive one retry after backoff.
A Retry-After response stops immediate retry. Remotive and credentialed calls do
not retry. Persisted minimum refresh intervals are 30 seconds for boards, an hour
for Himalayas, six hours for Remotive and 15 minutes for Jooble and Adzuna.
Use one database per deployment to preserve cooldowns. A direct live board read
or explicit board verification uses host pacing but bypasses the refresh interval.

## Career-page policy

Pages are off by default. The operator must check terms and authorize each exact
HTTPS URL in CAREER_ALLOWED_URLS. Prefer the board API when its identifier is known.
No login, userinfo, nonstandard ports, IP literals, query strings, redirects,
cookies, proxies or browser rendering. DNS is checked inside the aiohttp connector.
Reject a mixed DNS result if any destination is non-public. TLS verification stays on.
A redirect is denied without requesting its target. Treat suggested links as untrusted.

Fetch robots.txt before page content. A 404 permits checking the approved page.
Other failures, disallowed paths, excessive delays and access challenges stop the
crawl. Honor robots spacing with a minimum two-second interval. Only approved
same-host links can be visited. Each page defaults to 750,000 bytes and 10 seconds
(hard caps 2 MB and 20 seconds). Default depth zero, maximum two. Defaults allow
two pages and three newly detected boards per call, capped at five and ten.
Static anchors and JobPosting JSON-LD are supported. ATS links use a validated
slug with a fixed provider API origin. Automatically discovered boards use their
slug as the registry label until the operator supplies a display name via upsert.
The endpoint must return valid public listings before a new board is saved.

## Phase 5 retrieval and score

The parser extracts explicit labeled sections and dictionary skill mentions.
Each evidence section keeps up to 30 lines with 200 characters per line.
Preference headings and explicit overrides are separate from recommendations.
Missing years and graduation years remain unknown. The heuristics do not prove
proficiency, graduation, visa eligibility or employment history.

FTS5 searches title aliases, skill and role mentions in descriptions,
locations and relevant early-career titles separately using bound queries.
Each BM25 pass contributes up to CAREER_PASS_SIZE records. Stable IDs deduplicate
the union. Exhaustive mode streams all visible jobs. A heap retains the top
results, or up to 150 MCP lexical finalists for optional semantic reranking. Senior
titles are excluded for entry and internship searches. Intern searches require
an internship title. Location labels distinguish positive country or city
evidence, global listings and uncertain remote status. An explicitly different
location is filtered. Text matching cannot guarantee availability or residency.

- Role overlap earns up to 30 points using the best target role.
- Skills earn up to 35 points, the matched count divided by the larger of three
  or the number of recognized skills in the posting.
- A positive location match earns 20 and a matching level earns 15.
  Potential remote ("unconfirmed") earns 5 and unknown earns 0.
- Each missing mandatory item costs 20, or 10 for unknown experience.
  Total deductions are capped at 50 and cannot exceed earned points.
  Preferred clauses incur no mandatory deduction. Skill coverage still
  considers recognized mentions. Inferred skills never establish qualifications.
  A separate list of other skill mentions avoids representing every mention
  as mandatory. Output is floored at zero. Ties use the stable ID.

Optional semantic.py fits a small latent semantic analysis model per request.
It projects TF-IDF vectors onto up to 24 corpus dimensions using NumPy SVD
with up to 512 shared terms. Local cosine similarity contributes 10% of the
final score. Small samples, missing libraries and inference errors return the
lexical ordering with the fallback labeled. No vector or profile cache exists.

## Phase 4 discovery

Schema version 3 adds discoveries keyed by URL, origin and query and seeds
additional verified boards with INSERT OR IGNORE. Prior disabled rows survive.
The LangSearch adapter uses [the official POST API](https://docs.langsearch.com/api/web-search-api)
with a bearer token and a fixed query template from validated role and region
labels. Search snippets are discarded. Stripped URLs, discovery time, origin,
sanitized query, detected source key and verification state are persisted.
The automatic step only checks fixed public board APIs. A pending career page
still needs independent terms review and the exact local allowlist permission.
The page adapter records discovered ATS provenance too. Brave suggestions
stay transient.

Himalayas search uses page 1 onward, country, role and recent sorting. Short
pages are valid. Browse sends limit and nextCursor, then checks listed countries
and standard UTC offsets locally. Empty restrictions are unrestricted. A page
budget, job cap and cursor loop detection bound the walk. Partial failures retain
the good records and the prior snapshot. The provider's pubDate becomes
updated_at, not posted_at. Job timestamps, links and attribution survive storage.


## Geographic evidence and evaluation

geography.py maps Indian states and union territories, selected cities and
aliases offline. Structured offsets and country restrictions take precedence.
Foreign-market names and requirement phrases are curated heuristics. Unrecognized
places stay unknown. Review ambiguous place names and complex eligibility clauses.
requirements.py handles clause and section cues, degree variants, lower bounds
of experience ranges and explicit student evidence. taxonomy.py owns skill aliases.

Schema 4 adds twelve boards using insert-or-ignore. career-stats counts stored
rows, active rows and deduplicated visible jobs separately. Breakdowns use visible
jobs. India remote includes worldwide listings. Potential remote is separate.
Internship and entry counts use title cues and exclude interns from entry.
The experience bucket includes explicit fresh graduates and minima through two
years with no stated upper bound above two. Date windows use posted_at only.
Employer and location leaders use source labels.

scripts/evaluate.py reads the pinned Phase 4 profile and matcher from Git
(7523aab) and uses a temporary database. tests/relevance.csv has 25 synthetic
postings graded 0 (irrelevant) through 3 (strong) for each of two profiles.
Precision and recall use positive grades, precision divides by ten, and NDCG
uses exponential gain. Average each metric across profiles. Geographic accuracy
uses India, and mandatory accuracy checks for any unmet prerequisite with a
zero-year probe lacking qualifications, using a neutral title and no location
filter. Each classification uses 25 labels. These curated regression cases
cannot establish accuracy across the job market.


## Phase 6 discovery and results

Schema 6 adds a persistent verification queue and marks keyed by job ID.
Seed inserts preserve disabled rows. The discovery CLI records file fingerprints,
approved page origins and sanitized LangSearch provenance. It can check 0-100
boards per run, default 10. The SQLite lease expires after 180 seconds and
verification times out after 90 seconds. Empty or transient failures retry on
later invocations after 15 minutes, doubling to one day. A 429 waits at least a
day. HTTP 400, 401, 403 and 404 end the attempt. The queue stores counts, errors
and next eligible times. No background requests occur. Only a clean nonempty
public response registers a board. CLI page review ignores embedded job data.
Legacy MCP upsert and page operations retain their explicit snapshot behavior.

The Streamlit session holds one ranking keyed by profile, retrieval settings,
database, source check times, enabled state, visible count and next expiry.
Only saved/dismissed IDs and their state persist in SQLite. Cache memory scales
with matching summaries. Fetch full descriptions for open details and the bounded
semantic pool. Below the pool, lexical results remain accessible. Ties use posting
IDs. Apply list, freshness, role, geographic, source, employer and score filters
before the employer cap and page slice. Employers are grouped by case-folded
display label. Uncapped group members remain available in nested pages.

career-stats reports jobs and distinct employer labels per intersection. Recent
relevance means a software title cue, confirmed India or worldwide eligibility
and a posted_at within seven days. No resume enters analytics. Potential remote
is an inference kept separate from confirmed remote and unknown geography.
A remote flag alone never proves an applicant can work from India.

## Local model selection and the standalone demo

The model registry reads CAREER_AGENT_MODEL at startup. The HTTP router and
the LangChain adapter use CAREER_AGENT_ENDPOINT with loopback HTTP only.
Both filter the Ollama catalog for remote markers before dispatch. A trusted
local server is required because these checks rely on its metadata. The
router rejects collisions between local tags and configured cloud IDs.
Use a different local alias when needed. Custom models use their own reasoning
defaults. Test JSON schema support and latency before using a new model.

The standalone demo uses fictional inputs and in-memory evidence and usage
stores. It calls the fit module directly without opening the job index.
Only an explicit comparison invokes Ollama, with LOCAL_ONLY enforced.
It demonstrates evidence assessment independently of job search or planning.

Without embeddings, fit retrieval keeps the original BM25 hits first and
uses spare slots for terms from the same relationship rules used in assessment.
For example, a background processing requirement can retrieve offline queue
evidence. This adds candidates for review without promoting a related skill
to a direct match. Four hits per requirement remain the upper bound.

## Single-user web workspace

The Vite build in `web/` produces local assets in `src/career_agent/static/`.
The `career-ui` command serves them and the FastAPI routes on one loopback
port. The browser calls the existing storage and fit services through Python.
The UI has no direct access to credentials or model endpoints. MCP and
Streamlit remain independent entry points.

The API checks host, origin and a custom request header for writes and
analysis. These browser protections do not authenticate local processes.
Do not expose this server on a LAN or use it on a shared host. Uploads go
through the existing parser. A temporary in-memory evidence library supports
each match. Submitted lines are treated as user assertions for retrieval
and never become verified entries in the persistent library.

Cloud dispatch requires the server flag, a configured provider, selection
in the UI and approval. The preview returns provider request bodies without
headers. The server retains only a random token, a digest of inputs and
outgoing bodies, and an expiry. The token expires after five minutes and
is consumed once. The server rebuilds the packet and checks the digest
before invoking the existing approved router and persistent quota ledger.
The ledger records usage metadata. Reloading clears browser state, and
cannot retract data already sent to a provider.
