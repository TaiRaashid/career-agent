# Local measurements on 29 December 2026

Phase 8 c18075c477625ffdceecefe4d28c6f07693fe5fa, 14:43 UTC, SQLite backup.
181 tests passed in 40.53 s, both Ruff checks clean.

| Synthetic request | Planned 120 | Bounded | All 14,086 |
|---|---:|---:|---:|
| Python backend internship | 1 | 0/920 | 1 |
| React full-stack internship | 0 | 0/830 | 0 |
| Java entry software engineer | 3 | 5/919 | 7 |

Counts use the same profile, matching.evaluate and SearchIntent.reject across
the three retrieval paths. The planned path uses fixed role and career-stage
phrases, without model randomness. Only four titles globally mention backend and
intern together. Exhaustive scoring finds two candidates including description
matches, rejects one for unknown location and accepts the same count as planned.
Increasing pagination or reordering cannot create another eligible result here.
The bounded matcher retrieved only the unknown one. For entry-level roles
there is real room to increase retrieval budgets. Of 931 exhaustive scores,
506 failed location, 314 role and 104 level. Across the entire index just two
India-compatible early software titles have publication dates in the past month,
none in the last week.

## Discovery audit

Ran `python -m career_agent.audit` on two backups, at 14:43 and 14:47 UTC.
The expanded copy includes only the ten new boards. No full refresh of the
other boards was used for the comparison. Relative date counts move over time.
At a later check each seven-day count was one lower. The original index was
left intact. The Phase 9 migration was also exercised on a separate trial
of the import. The next selected Portcast refresh took 5.7 s and classified
four unchanged, zero new, updated or retired.

| Measure | Phase 8 | Expanded |
|---|---:|---:|
| Stored / active / distinct | 14,086 each | 14,318 each |
| Explicitly expired / duplicate / last seen over 7 days ago | 0 / 0 / 0 | 0 / 0 / 0 |
| Distinct employer labels | 390 | 400 |
| Enabled boards with successful nonempty history | 137 | 147 |
| Confirmed India nonremote | 2,926 | 3,053 |
| India-compatible remote | 506 | 525 |
| India-compatible total | 3,432 | 3,578 |
| Intern / entry / graduate titles worldwide | 225 / 526 / 79 | 235 / 537 / 80 |
| India-compatible intern / entry / graduate | 55 / 249 / 3 | 61 / 259 / 4 |
| Software titles worldwide / India-compatible | 2,251 / 433 | 2,269 / 444 |
| India-compatible software intern / entry / graduate | 8 / 10 / 1 | 8 / 10 / 1 |
| Of those, remote software intern / entry | 4 / 5 | 4 / 5 |
| Posted within 24 hours / 7 days / 30 days | 0 / 316 / 4,075 | 1 / 322 / 4,118 |
| India-compatible early software within same windows | 0 / 0 / 2 | 0 / 0 / 2 |
| Unknown publication | 3,380 | 3,500 |

Counts are heuristics over enabled, unexpired, identity-deduplicated records.
Identity uses exact non-root application or source URL with ID fallback.
Removed records cannot be reconstructed from Phase 8. Zero expired does
not establish that every listing is open. India-compatible means confirmed
or worldwide under the existing geography checks, without legal assessment.
Entry excludes internships and includes graduate, junior, associate and
other EARLY patterns. Graduate overlaps categories. Software title keywords
include backend, frontend and full-stack. Generic developers can be missed.
The expanded audit found the same accepted counts for all three profiles
in all three paths. Bounded candidate counts became 918, 834 and 918.

**Providers.** Ashby 3,454 → 3,566 and Lever 3,014 → 3,134.
Unchanged counts were Greenhouse 7,062, Arbeitnow 300, Jobicy 100,
Himalayas 60, SmartRecruiters 60, We Work Remotely 25 and Remotive 11.

**Country labels.** The separate place-string classifier recognizes Indian
aliases and a limited list of country names. It does not geocode cities abroad.
India 3,232 → 3,375, United States 1,701 → 1,710, Mexico 100 → 101,
multiple 223 → 225 and unknown 4,848 → 4,925. Unchanged were
Argentina 8, Australia 152, Austria 51, Belgium 23, Brazil 220, Canada 228,
Chile 1, China 137, Colombia 9, Denmark 10, Finland 4, France 101, Germany 233,
Greece 16, Hungary 8, Indonesia 93, Ireland 197, Israel 31, Italy 27, Japan 245,
Malaysia 134, Netherlands 126, New Zealand 12, Nigeria 1, Norway 6, Pakistan 8,
Philippines 77, Poland 188, Portugal 71, Romania 33, Saudi Arabia 7, Singapore 330,
South Africa 7, South Korea 61, Spain 123, Sweden 82, Switzerland 34, Taiwan 97,
Thailand 89, Turkey 2, United Arab Emirates 6, United Kingdom 622 and Vietnam 72.

**Live verification.** On December 29 the paced board adapters returned at
least one job and no reported parsing errors for 59 Greenhouse, 28 Lever
and 38 Ashby existing boards. Another 12 SmartRecruiters boards counted
only from prior snapshots. Of 12 newly investigated boards, Zynga Early
Careers and JobTwine returned empty and were omitted. The new registry
contains Ashby Meraki Labs 20, Bureau 18, Josys 18, LG Ad Solutions 16,
Airbound 22 and CertifyOS 18, plus Lever RosaicLabs 21, Omni Design
Technologies 56, Portcast 4 and Dozee 39. Total live nonempty boards 135.
Board availability does not establish that any particular job remains open.

## Synthetic recommendation comparison

Three fictional profile interests (backend, web, platform) times five histories
on the same 22 held-out postings. One duplicate input is deliberately repeated.
Feedback examples use separate IDs 100 and above. Each profile has eight
manually assigned binary positives independent of scores. IDs 19 and 20
are unknown location and already applied. All strategies share hard filters
and deterministic matching scores. Preference and learned modes include
diversity and exploration, so comparison with baseline includes those effects.
Cold has no training actions, sparse one save, conflict opposite votes,
positive three signals and drift five old negatives followed by five saves.
No optimization on the holdout.

| Mode | P@10 | R@10 | NDCG@10 | MRR | Employers@10 | ms | KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | .7667 | .9583 | .9359 | 1 | 8.33 | 1.54 | 7.94 |
| Explicit | .7333 | .9167 | .8613 | .8333 | 10 | 3.30 | 8.17 |
| Learned | .7533 | .9417 | .8787 | .8333 | 10 | 5.14 | 9.37 |

All had 20 eligible unique recommendations and zero top-ten duplicate or
hard-violation rate. Times and peak Python allocations are arithmetic means
over ranking calls with tracemalloc enabled, excluding retrieval, journal
construction, model and UI. Learned NDCG by history was .8613, .8867,
.8613, .8977 and .8867. Learned increased NDCG by .0174 over explicit
and lost .0572 against baseline. More distinct employers came at the
expense of relevant repeat employers. This small repeated corpus cannot
predict real user preference or establish statistical significance.

## Real local workflow and fault injection

On the expanded test copy using local Qwen3.5 2B, each run made one model
attempt. First backend attempt hit the 35 s planner timeout, returning zero
after profile recovery in 48.25 s. Entry software returned three from 120
in 14.91 s with no fallback. A backend retry with timeout 60 returned one
from 120 in 8.50 s with no fallback. These are total elapsed times. Model
warmth and different timeouts prevent attributing latency to the code change.
The separate injected unavailable planner used zero model calls and recovered
one from 120 in 6.30 s through the new internship recovery path. Real stdio
tools observed were process_resume, get_source_status, search_jobs and
match_jobs. No model or network is required for the synthetic ranking table.

To repeat the two live searches on the configured index, use this PowerShell
snippet after setup. Change Settings to include timeout=60 for the retry.

```powershell
@'
import asyncio
from career_agent.agent import Settings,run
from career_agent.personal import Preferences,Journal
from career_agent.models import Job
from career_agent.recommend import Memory
j=Journal()
j.save(Preferences(preferred=["Python"],locations=["India"],require_location=True))
j.record(Job(job_id="job-222",title="Backend Intern",company="Synthetic"),action="Saved",skills=["Python"])
async def main():
 for goal in ["Find backend internships in India","Find entry level software engineer roles in India"]:
    s=await run(goal,text="Skills: Python, FastAPI, SQL, Java, Git",memory=Memory.read(j),config=Settings(history=":memory:"))
    print(goal,s.calls,s.valid_actions,s.elapsed,s.fallback,s.reasons,s.errors,len(s.retrieved),len(s.final),[v["tool"] for v in s.history if v["node"]=="execute_mcp_tool"],[v for v in s.adjustments.values()],flush=True)
asyncio.run(main())
'@ | uv run --locked --all-extras python -
```
