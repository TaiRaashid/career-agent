# Phase 9 | Personal discovery

## Run on Windows

Python 3.12 and uv suffice for CLI discovery and ranking. There are no new
dependencies. Use the existing local Ollama installation for Agent Mode.

```powershell
Set-Location 'H:\JOB AGENT\career-agent'
git switch feat/phase-9-personalized-discovery
uv sync --locked --all-extras
uv run --locked --all-extras streamlit run app.py
```

**Preferences** and **Daily dashboard** start with an empty in-memory journal.
Click **Open persistent private store** before entering data to use
`%LOCALAPPDATA%\CareerAgent\personal.sqlite3`. Switching stores replaces the
temporary session. This journal is separate from the public index, Phase 8
evidence and agent traces. SQLite files and CSV exports are plaintext. Protect
the Windows account and store exports outside the checkout. Closing the store
does not delete it. Preferences has separate reset, forget-feedback and erase
controls. Erase clears journal tables, including applications. It cannot recall
exports or backups. Old Matching bookmarks stay in the original index.

1. Review a profile in Matching or enter target roles in Preferences. Technology
   names should match the existing taxonomy. Required means every listed
   technology must be mentioned. Excluded means no recognized mention.
   This cannot determine proficiency or distinguish negative mentions. Use
   location and freshness checkboxes for mandatory constraints. Unknown dates
   cannot satisfy a required window. Requiring remote needs a true remote flag,
   excluding remote needs a false one. Hybrid uses the location label. The
   original Matching and Agent Mode retain their eligibility rules.
2. Choose a dashboard view. Strong matches use bounded profile retrieval.
   New views use first sightings, publication uses provider dates and new
   employers require no earlier or undated observation for the employer name.
   Set the checkpoint explicitly after reviewing results to define the next
   discovery interval. Filters, sorting, result limits and paging apply to ranked
   views. Use Agent results for feedback on the last run.
3. Record **Interested**, **Saved** or a reason for hiding an item. Viewing
   has no effect. The newest active action per ID wins. Use Review or undo
   activity to reverse a mistake, or record a replacement. The saved list
   combines active legacy bookmarks, saved feedback and saved tracker stages.
4. **Track application** creates a Discovered snapshot. Open Applications to
   change status, edit notes or dates, review history and export CSV.
   **Applied** requires confirmation of an action already taken elsewhere.
   Job ID or the same non-root application URL blocks another Applied event,
   even after later transitions. Undo incorrect events before entering corrections.
   Different URLs for the same vacancy can evade this check. Export quotes cells
   and prefixes potential spreadsheet formulas. Treat third-party titles as data.
   Saved snapshots remain available after expiry. Prepare document passes the
   selected ID to Phase 8, which resolves the active job and still requires
   human review. No document persistence, messaging or submission was added.
5. In Agent Mode opt into dashboard context and choose ranking or a scope.
   New jobs and new employers use the manual checkpoint. Similar to saved uses
   Saved feedback only. The saved deadline view reads the next seven days locally.
   Search still uses India and eligible worldwide locations. The authorized
   snapshot filters retrieved IDs and scores eligible matches locally. It cannot
   guarantee the agent retrieves all new jobs within its budget. Use the dashboard
   for the wider discovery window. Preferences never become candidate skills.
   Notes, salary, graduation, availability and snapshots stay out of model prompts.
   There is no new MCP tool or private SQL access. Planner failure on an authorized
   internship search can use the validated role and internship phrases for
   paged indexed retrieval. Existing model, tool, candidate and time limits apply.

## Ranking decisions

Baseline orders the existing deterministic scores subject to the same hard
filters, prior actions and identity deduplication. Explicit adds up to 9 points
for preferred technology mentions, 6 for titles, 3 each for location and work
arrangement, 4 each for career stage and publication window, and 2 for company
or industry keywords in title or employer. Graduation year, availability and
salary or stipend remain review-only because comparable fields are often missing.
Rank points can exceed 100 and are not probabilities.

Learned adds at most six points in either direction. The latest twenty
relevant, distinct job actions vote on overlapping title tokens or stack.
The first five get unit weight, older ones half. Positive votes use either
overlap. Wrong role only affects title similarity and irrelevant skills only
affects skill similarity. Other negatives suppress the item without penalizing
an employer. Contradictions can cancel and no history gives explicit ranking.
Both optional modes defer repeated employers and reserve the tenth distinct
slot for a baseline candidate when available. The dashboard shows observed
score adjustments and deferrals. The [small benchmark](BENCHMARK9.md)
supports retaining the original default. There is no fitted model.

## Public data and scheduling

The following commands operate on the configured index. To isolate a trial,
set `$env:CAREER_DB = Join-Path $env:TEMP 'career-trial.sqlite3'` first.
Omit this override for normal use. Import and refresh contact public boards.
The import accepts CSV or JSON with company, provider and board fields and
skips existing keys including disabled entries. Independently check board
ownership and provider terms before adding rows. The source log records
the canonical board URL, verified source, provider and time without filenames.

```powershell
uv run --locked --all-extras career-ingest --import-boards .\src\career_agent\india_boards.csv
uv run --locked --all-extras python -m career_agent.daily refresh --hours 24
uv run --locked --all-extras python -m career_agent.daily refresh --source lever:portcast --source ashby:bureau
uv run --locked --all-extras python -m career_agent.daily new --hours 48 --limit 25
uv run --locked --all-extras python -m career_agent.daily history --limit 10
uv run --locked --all-extras python -m career_agent.daily coverage --hours 168
```

Refresh without source arguments selects enabled, due, configured public
providers, excluding credential-based feeds and career-page crawling.
Selected sources still honor reservations. Board reservations last 120 seconds
against a 90-second request budget. Feed cooldowns remain provider-specific
including six hours for Remotive. A 429 or Retry-After during refresh defers
the source at least an hour and respects longer waits. Public adapters keep
bounded retries for transport and transient server errors. No generic refresh
can infer that a missing item on a windowed feed has closed. Monitor stale
records and confirm availability at the source.

Schema 7 adds observations and per-source changes transactionally. Existing
records have unknown first-seen dates until genuine new IDs appear. Last seen
is jobs.seen. The SHA-256 digest excludes retrieval time. Unchanged records
advance seen without rewriting JSON or FTS. Content changes update both.
Reappearing IDs preserve their first sighting. The added counter includes
reactivations. Explicit expiry removes visibility even between runs.
Only complete successful Greenhouse, Lever and Ashby listings retire omissions.
Partial includes windowed sources even on success. A crash can leave a run
without finish time. Per-source transactions roll back incomplete writes and
the next due refresh retries after reservation expiry. Check source errors and
run history before retrying. Imports have no scheduled run ID.

Optional Windows Task Scheduler commands follow. Install only after syncing
the default project environment. Uses the project working directory and
logged-in user environment. The task ignores overlapping instances.
Repeat Install to replace the same named task. No task is enabled by setup.

```powershell
.\scripts\Daily.ps1 Inspect
.\scripts\Daily.ps1 Install -At '09:00'
.\scripts\Daily.ps1 Inspect
.\scripts\Daily.ps1 Remove
```

## Provider review

- [Greenhouse](https://developers.greenhouse.io/job-board.html),
  [Lever](https://github.com/lever/postings-api) and
  [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api)
  supply the public employer listing adapters used for verification.
  [SmartRecruiters](https://developers.smartrecruiters.com/docs/endpoints)
  remains a bounded India listing and detail adapter. Skip denied requests.
- Existing public feeds include [Himalayas](https://himalayas.app/api),
  [Remotive](https://remotive.com/remote-jobs/api),
  [Arbeitnow](https://arbeitnow.com/blog/job-board-api),
  [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) and
  [Jobicy](https://jobicy.com/jobs-rss-feed). Preserve attribution and limits.
- [Workable](https://help.workable.com/hc/en-us/articles/115012771647-Using-the-Workable-API-to-create-a-careers-page)
  and [Teamtailor](https://docs.teamtailor.com/) document authenticated APIs.
  No credentials are sought. [Recruitee offers](https://docs.recruitee.com/reference/offers)
  and [Personio XML](https://developer.personio.de/docs/retrieving-open-job-positions)
  are potential employer-specific feeds. Neither was added without a verified
  relevant employer and usable terms. Expansion uses existing adapters.
- Keep controlled JobPosting extraction limited to explicitly authorized pages
  and existing robots, host and request checks. No search results grant crawl
  permission. No browser automation was added.

## Verification

```powershell
uv sync --locked --all-extras
uv run --locked --all-extras pytest -q -p no:cacheprovider
uv run --locked --all-extras ruff check .
uv run --locked --all-extras ruff format --check .
uv run --locked --all-extras python -m career_agent.personal_eval
uv run --locked --all-extras python -m career_agent.audit
$env:UV_PROJECT_ENVIRONMENT = Join-Path $env:TEMP 'career-phase9-isolated'
uv run --locked --exact pytest -q -p no:cacheprovider
Remove-Item Env:UV_PROJECT_ENVIRONMENT
```

The final audit includes three exhaustive passes and can take minutes.
Tests use synthetic data, mock HTTP and temporary databases. For the live
local trial see BENCHMARK9.md.
