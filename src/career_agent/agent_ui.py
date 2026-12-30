"""Streamlit keeps the worker and private results in this session only."""

import asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from threading import Event

import streamlit as st
from pydantic import ValidationError

from .agent import Planner, Settings, run
from .intent import SearchIntent
from .profile import read_upload
from .taxonomy import PATTERNS


def edit_filters(goal):
    intent = SearchIntent.parse(goal)
    with st.expander("Review and edit interpreted preferences", expanded=True):
        st.caption(
            "Each OR group needs one match. All groups and required skills apply together."
        )
        data = intent.model_dump()
        for key in ("roles", "aliases", "locations", "excluded_locations", "exclusions"):
            raw = st.text_input(key.capitalize() + " (comma separated)", ", ".join(data[key]))
            data[key] = [v.strip() for v in raw.split(",") if v.strip()]
        for key in ("required", "preferred", "excluded"):
            data[key] = st.multiselect(key.capitalize() + " skills", list(PATTERNS), data[key])
        groups = st.text_input(
            "OR groups (Java | Python ; AWS | Azure)",
            " ; ".join(" | ".join(group) for group in data["alternatives"]),
        )
        data["alternatives"] = [
            [v.strip() for v in group.split("|")]
            for group in groups.split(";")
            if group.strip()
        ]
        for key, choices in {
            "level": ["any", "intern", "entry", "experienced"],
            "remote": ["any", "required", "preferred", "excluded"],
            "student": ["any", "preferred", "required"],
        }.items():
            data[key] = st.selectbox(key.capitalize(), choices, index=choices.index(data[key]))
        data["recent"] = st.checkbox("Prefer recent postings", intent.recent)
        data["worldwide_only"] = st.checkbox("Worldwide only", intent.worldwide_only)
        data["days"] = (
            st.number_input("Maximum age in days (0 disables)", 0, 365, intent.days or 0)
            or None
        )
        return SearchIntent.model_validate(data)


async def worker(kwargs, events, cancel):
    task = asyncio.create_task(run(**kwargs, progress=events.put))
    while not task.done():
        if cancel.is_set():
            task.cancel()
            break
        await asyncio.wait([task], timeout=0.25)
    return await task


def render():
    st.subheader("Agent Mode · India and eligible worldwide jobs")
    try:
        config = Settings()
        online = asyncio.run(Planner(config).healthy())
    except (ValidationError, ValueError):
        st.error("Check CAREER_AGENT settings and loopback endpoint.")
        return
    st.caption(
        f"{config.model} · "
        + ("Installed locally" if online else "Unavailable · deterministic matching available")
    )
    st.info(
        "Use job keywords only in the goal. India is fixed. Remote requires a "
        "remote flag. Unknown locations are excluded. Review eligibility yourself."
    )
    goal = st.text_area("Goal", "Find backend and full-stack internships in India")
    choices = ["Paste resume", "Upload PDF or DOCX", "Synthetic demo"]
    if "reviewed" in st.session_state:
        choices.insert(0, "Reviewed matching profile")
    source = st.selectbox("Candidate", choices)
    methods = ["schema", "native", "hybrid", "deterministic"]
    from .llm.base import GROQ
    from .planning import CLOUD, PublicPlanner

    engines = [
        "Local AI agent",
        "Deterministic search",
        "Groq cloud agent",
        "Gemini cloud agent",
    ]
    engine = st.selectbox("Search engine", engines, index=int(config.deterministic))
    method = st.selectbox(
        "Planning strategy",
        methods,
        index=methods.index(config.method),
        disabled=engine != engines[0],
    )
    if engine != engines[0]:
        method = "deterministic" if engine == engines[1] else "schema"
    try:
        intent = edit_filters(goal)
    except ValueError:
        st.warning("Review goal, technology names, location and conflicting filters.")
        return
    kwargs = dict(
        goal=goal,
        intent=intent,
        config=config.model_copy(
            update={
                "deterministic": method == "deterministic",
                "method": config.method if method == "deterministic" else method,
            }
        ),
    )
    if source == "Paste resume":
        kwargs["text"] = st.text_area("Resume text")
    elif source == "Upload PDF or DOCX":
        upload = st.file_uploader("Local resume", type=["pdf", "docx"])
        if upload:
            try:
                kwargs["text"] = read_upload(upload.name, upload.getvalue())
            except ValueError:
                st.error("Check document type, text and size.")
                return
    elif source == "Synthetic demo":
        kwargs["text"] = "Skills: Python, Java, SQL, FastAPI, Git, React"
    else:
        kwargs["profile"] = st.session_state.reviewed
    state = st.session_state
    if "journal" in state and st.checkbox(
        "Use dashboard preferences and feedback for this run"
    ):
        from .daily import recent
        from .recommend import Memory

        journal = state.journal
        scope = st.selectbox(
            "Private filter",
            [
                "All eligible",
                "Similar to saved",
                "New since checkpoint",
                "New employers since checkpoint",
                "Saved deadlines within 7 days",
            ],
        )
        allowed = None
        if scope.startswith("Saved deadlines"):
            from datetime import date, timedelta

            from .models import JobSummary

            today = date.today()
            saved = {k for k, r in journal.current("action").items() if r["action"] == "Saved"}
            due = [
                r
                for k, r in journal.current().items()
                if (k in saved or r["stage"] == "Saved")
                and r["deadline"]
                and today.isoformat()
                <= r["deadline"]
                <= (today + timedelta(days=7)).isoformat()
            ]
            st.caption(f"{len(due)} saved deadlines · local lookup only")
            for row in sorted(due, key=lambda r: r["deadline"]):
                j = JobSummary.model_validate_json(row["snapshot"])
                st.text(f"{row['deadline']} / {j.company} / {j.title}")
            return
        if "checkpoint" in scope:
            since = journal.get("checkpoint")
            if not since:
                st.warning("Set a search checkpoint in Daily dashboard first.")
                return
            allowed = set(recent(since, "employers" in scope))
        modes = ["baseline", "explicit", "learned"]
        mode = (
            "learned"
            if scope == "Similar to saved"
            else st.selectbox(
                "Private ranking", modes, index=modes.index(state.get("ranking", "baseline"))
            )
        )
        kwargs["memory"] = Memory.read(journal, mode, allowed, scope == "Similar to saved")
        if scope == "Similar to saved" and not kwargs["memory"].signals:
            st.warning("Record Saved feedback on the dashboard first.")
            return
        st.caption(
            "Applied and dismissed jobs excluded. Check saved deadlines in Applications."
        )
    consent = True
    if engine in engines[2:]:
        import hashlib
        import json

        from .fit import redact

        model = st.selectbox(
            "Cloud planner", [m for m in CLOUD if (m in GROQ) == (engine == engines[2])]
        )

        def clean(value):
            if isinstance(value, list):
                return [clean(v) for v in value]
            return redact(value) if isinstance(value, str) else value

        public = {k: clean(v) for k, v in intent.model_dump().items()}
        st.caption(
            "Review public search filters. Only these, previous model terms, "
            "aggregate counts, exclusion categories and remaining budget go to the provider."
        )
        st.json(public)
        stamp = hashlib.sha256((model + json.dumps(public)).encode()).hexdigest()
        consent = st.checkbox("Authorize cloud planning for this search", key="plan" + stamp)
        kwargs["planner"] = PublicPlanner(model, public)
    if st.button("Start agent", disabled="worker" in state or not consent, type="primary"):
        state.pop("answer", None)
        state.events = Queue()
        state.cancel = Event()
        state.trace = []
        pool = ThreadPoolExecutor(max_workers=1)
        state.worker = pool.submit(asyncio.run, worker(kwargs, state.events, state.cancel))
        pool.shutdown(wait=False)
        st.rerun()

    @st.fragment(run_every=1 if "worker" in state else None)
    def monitor():
        if "worker" in state:
            if st.button("Cancel"):
                state.cancel.set()
            done = state.worker.done()
            while True:
                try:
                    state.trace.append(state.events.get_nowait())
                except Empty:
                    break
            if done:
                try:
                    state.answer = state.pop("worker").result()
                except (Exception, asyncio.CancelledError):
                    state.failure = "Run stopped. Check history access and MCP installation."
                st.rerun()
            st.write("Running", state.trace[-1]["node"] if state.trace else "Starting MCP")
        if "failure" in state:
            st.error(state.pop("failure"))
        if state.get("trace"):
            st.dataframe(state.trace, hide_index=True)
        if "answer" in state:
            s = state.answer
            st.caption("Deterministic fallback used" if s.fallback else "Indexed agent search")
            if any(a["method"] in CLOUD for a in s.attempts):
                from contextlib import closing

                from .evidence import ROOT
                from .llm.quotas import Ledger

                ledger = Ledger(ROOT / "llm.sqlite3")
                with st.expander("Rolling quota usage"), closing(ledger.db):
                    st.dataframe(ledger.stats(), hide_index=True)
            st.write("Applied filters", s.intent.model_dump() if s.intent else {})
            st.write(
                f"{len(s.retrieved)} retrieved · {len(s.excluded)} excluded · "
                f"{len(s.shortlist)} eligible · "
                f"{len({m.job.company.casefold() for m in s.shortlist.values()})} employers"
            )
            st.write(
                f"{sum(e['node'] == 'refine' for e in s.history)} refinements · "
                f"{sum(a['ms'] for a in s.attempts)} ms model time · {s.elapsed:.2f} s total"
            )
            if s.excluded:
                st.write("Exclusions", dict(Counter(s.excluded.values())))
            if not s.final:
                st.info(
                    "No verified results. "
                    + (
                        "Most common exclusion: "
                        + Counter(s.excluded.values()).most_common(1)[0][0]
                        if s.excluded
                        else "Review coverage, keywords and the execution warnings."
                    )
                )
            if s.reasons:
                st.text(
                    ("Fallback and search events" if s.fallback else "Search events")
                    + " · "
                    + ", ".join(s.reasons)
                )
            for p in s.passes:
                st.text(
                    f"{', '.join(p['queries'])} · offset {p.get('offset', 0)} · "
                    f"{p['returned']} returned · {p['eligible']} eligible"
                )
            for a in s.attempts:
                st.text(f"{a['method']} · {a['ms']} ms · {a['tokens'] or 'unknown'} tokens")
            for error in s.errors:
                st.warning(error)
            for action in s.strategy:
                st.text(f"{action.tool} · {action.query}")
            for i, m in enumerate(s.final, 1):
                j = m.job
                with st.container(border=True):
                    if j.job_id in s.adjustments:
                        changes, note = s.adjustments[j.job_id]
                        st.write("Personal adjustments", changes, note)
                    st.text(f"{i}. {j.company} | {j.title} | {m.score}/100")
                    from .fit_ui import link

                    link(j, "agent" + j.job_id)
                    st.text(f"{j.location} | {m.location_status} | {j.posted_at or 'Undated'}")
                    st.text(f"{j.job_id} · {j.attribution or j.source}")
                    st.text("Matched: " + ", ".join(m.matched_skills))
                    for gap in m.missing_requirements:
                        st.text(gap)
                    if j.source_url:
                        st.link_button("Source", str(j.source_url), key=f"agent-src{i}")
                    if j.application_url and j.application_url != j.source_url:
                        st.link_button(
                            "Application page", str(j.application_url), key=f"agent-link{i}"
                        )

    monitor()
