"""Private Streamlit views. Only explicit clicks change the journal."""

from datetime import date, timedelta

import streamlit as st
from pydantic import ValidationError

from . import matching, storage
from .daily import cutoff, recent
from .models import JobSummary
from .personal import ACTIONS, STATES, Journal, Preferences
from .profile import Profile
from .recommend import Memory, features, fresh, rank


def navigate(page, job=None):
    if job:
        st.session_state.prepare_job = job
    st.session_state.navigation = page


def preferences(journal):
    st.caption(
        "Comma-separated lists. Required and excluded technologies are hard filters. "
        "Company and industry keywords match titles and names. Graduation, availability "
        "and compensation are private review fields only. Leave unknowns blank."
    )
    data = journal.preferences().model_dump()
    with st.form("prefs" + str(st.session_state.get("revision9", 0))):
        cols = st.columns(2)
        for i, (k, v) in enumerate(data.items()):
            col = cols[i % 2]
            label = k.replace("_", " ").capitalize()
            if isinstance(v, list):
                raw = col.text_input(label, ", ".join(v))
                data[k] = [x.strip() for x in raw.split(",") if x.strip()]
            elif isinstance(v, bool):
                data[k] = col.checkbox(label, v)
            elif k in ("remote", "hybrid", "internships", "level"):
                choices = list(Preferences.model_fields[k].annotation.__args__)
                data[k] = col.selectbox(label, choices, choices.index(v))
            else:
                data[k] = (
                    col.text_input(
                        label,
                        str(v or ""),
                        placeholder="YYYY-MM-DD" if k == "availability" else None,
                    )
                    or None
                )
        if st.form_submit_button("Save preferences"):
            try:
                journal.save(Preferences.model_validate(data))
                st.success("Preferences updated")
            except ValidationError as e:
                for error in e.errors():
                    st.error(" ".join(map(str, error["loc"])) + " " + error["msg"])
    if st.checkbox("Enable reset controls"):
        if st.button("Reset preferences"):
            journal.save(Preferences())
        elif st.button("Forget feedback and learning"):
            journal.forget_feedback()
        elif st.button("Delete all preferences, feedback and application history"):
            journal.erase()
        else:
            return
        st.session_state.revision9 = st.session_state.get("revision9", 0) + 1
        st.rerun()


def actions(journal, j, stack=()):
    from .fit_ui import link

    link(j, "dashboard" + j.job_id)
    key = j.job_id
    a, b, c = st.columns(3)
    action = a.selectbox("Feedback", [x for x in ACTIONS if x != "Applied"], key="fb" + key)
    if b.button("Record feedback", key="save" + key):
        journal.record(j, action=action, skills=stack)
        st.rerun()
    c.button(
        "Prepare document",
        key="prep" + key,
        on_click=navigate,
        args=("Application Preparation", j),
    )
    if st.button("Track application", key="track" + key):
        if key not in journal.current():
            journal.record(j, stage="Discovered")
        st.session_state.track_id = key
        st.rerun()


def tracker(journal, rows):
    if not rows:
        st.info("Use Track application from Daily dashboard.")
        return
    today = date.today().isoformat()
    scope = st.selectbox(
        "Queue", ["All", "Preparing", "Follow-ups due", "Deadlines within 7 days"]
    )
    visible = [
        r
        for r in rows.values()
        if scope == "All"
        or (scope == "Preparing" and r["stage"] in ("Preparing", "Ready to apply"))
        or (scope == "Follow-ups due" and r["followup"] and r["followup"] <= today)
        or (
            scope.startswith("Deadlines")
            and r["deadline"]
            and today <= r["deadline"] <= (date.today() + timedelta(days=7)).isoformat()
        )
    ]
    st.download_button(
        "Export full tracker CSV", journal.export(), "applications.csv", "text/csv"
    )
    if not visible:
        st.info("Queue empty")
        return
    jobs = {r["id"]: JobSummary.model_validate_json(r["snapshot"]) for r in visible}
    st.dataframe(
        [
            dict(
                company=jobs[r["id"]].company,
                title=jobs[r["id"]].title,
                status=r["stage"],
                deadline=r["deadline"],
                follow_up=r["followup"],
            )
            for r in visible
        ]
    )
    key = st.selectbox(
        "Application",
        list(jobs),
        index=list(jobs).index(st.session_state.track_id)
        if st.session_state.get("track_id") in jobs
        else 0,
        format_func=lambda k: f"{jobs[k].company} / {jobs[k].title} / {k}",
    )
    j = jobs[key]
    r = rows[key]
    if j.application_url:
        st.link_button("Recorded posting", str(j.application_url))
    st.button("Prepare document", on_click=navigate, args=("Application Preparation", j))
    from .fit_ui import link

    link(j, "tracker" + key)
    with st.form(f"update-{st.session_state.get('revision9', 0)}-{r['seq']}"):
        options = (
            ["Keep applied and update notes"] + list(STATES)
            if r["stage"] == "Applied"
            else STATES
        )
        stage = st.selectbox(
            "Status", options, 0 if r["stage"] == "Applied" else STATES.index(r["stage"])
        )
        notes = st.text_area("Private notes", r["notes"])
        deadline = st.date_input("Deadline", value=r["deadline"] or None)
        follow = st.date_input("Follow-up", value=r["followup"] or None)
        confirm = st.checkbox("I confirm I already applied outside CareerAgent")
        if st.form_submit_button("Update tracker"):
            try:
                journal.record(
                    j,
                    stage="Applied" if stage.startswith("Keep") else stage,
                    keep_applied=stage.startswith("Keep"),
                    notes=notes,
                    deadline=deadline,
                    followup=follow,
                    confirmed=confirm,
                )
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    for e in journal.events():
        if e["id"] == key:
            st.text(
                f"{e['at']} / {e['stage'] or e['action']} / {e['notes'] or ''} "
                f"/ deadline {e['deadline']} / follow-up {e['followup']}"
            )


def dashboard(journal, rows):
    count, sources, _ = storage.overview()
    last = max((s["success"] for s in sources if s["success"]), default="Unknown")
    st.caption(f"{count:,} indexed · Latest successful source refresh {last}")
    with st.expander("Source health and coverage"):
        st.dataframe(sources)
        if st.button("Compute coverage"):
            from .audit import report

            st.json(report())
    due = sum(
        bool(r["followup"] and r["followup"] <= date.today().isoformat()) for r in rows.values()
    )
    queue = sum(r["stage"] in ("Preparing", "Ready to apply") for r in rows.values())
    st.button(
        f"{queue} preparing or ready · {due} follow-ups due · Open Applications",
        on_click=navigate,
        args=("Applications",),
    )
    state = st.session_state
    mode = st.selectbox(
        "Ranking",
        ["baseline", "explicit", "learned"],
        index=["baseline", "explicit", "learned"].index(state.get("ranking", "baseline")),
    )
    state.ranking = mode
    memory = Memory.read(journal, mode)
    p = memory.prefs
    view = st.selectbox(
        "Opportunities",
        [
            "Strong matches",
            "Newly discovered",
            "New matching employers",
            "Recently published",
            "Saved",
            "Agent results",
        ],
    )
    hours = st.number_input("Discovery and publication window (days)", 1, 365, 7) * 24
    since = journal.get("checkpoint")
    if since and st.checkbox("Use saved discovery checkpoint " + since):
        start = since
    else:
        start = cutoff(hours)
    if st.button("Set search checkpoint to now"):
        journal.set("checkpoint", storage.now())
        st.rerun()
    st.caption(
        "Discovery uses first local sighting. Legacy sightings are unknown. "
        "Publication uses provider dates only. Strong matches use your last reviewed "
        "Matching profile or target titles. Applied and dismissed jobs are hidden."
    )
    if view == "Saved":
        saved = {k for k, v in storage.markers().items() if v == "saved"}
        saved.update(k for k, r in journal.current("action").items() if r["action"] == "Saved")
        saved.update(k for k, r in rows.items() if r["stage"] == "Saved")
        for j in storage.selected(sorted(saved)):
            with st.expander(j.company + " / " + j.title + " / " + j.job_id):
                actions(journal, j)
        st.caption(f"{len(saved)} saved IDs. Only active records shown here.")
        return
    discoveries = recent(start, view == "New matching employers")
    if view == "Agent results":
        matches = state.answer.final if "answer" in state else []
    else:
        profile = state.get("reviewed") or Profile(
            roles=(p.roles + p.aliases)[:6],
            locations=p.locations[:8] if p.require_location else [],
        )
        if not profile.locations and p.require_location:
            profile = profile.model_copy(update={"locations": p.locations[:8]})
        if not profile.roles and not profile.skills:
            st.info("Review a profile in Matching or add target roles in Preferences.")
            return
        if view.startswith("New"):
            pool = storage.selected(list(discoveries))
        elif view == "Recently published":
            with storage.connect() as db:
                ids = [
                    r[0]
                    for r in db.execute(
                        "SELECT id FROM visible WHERE "
                        "julianday(json_extract(data,'$.posted_at'))>=julianday(?)",
                        (cutoff(hours),),
                    )
                ]
            pool = storage.selected(ids)
        else:
            pool = matching.retrieve(profile)
        matches = [m for job in pool if (m := matching.evaluate(profile, job))]
        if view == "Recently published":
            matches = [m for m in matches if fresh(m.job, hours // 24, memory.now)]
    query = st.text_input("Filter by title, location or employer").casefold()
    picks = rank(
        [
            m
            for m in matches
            if query in f"{m.job.title} {m.job.company} {m.job.location}".casefold()
        ],
        memory,
    )
    a, b, c = st.columns(3)
    order = a.selectbox("Sort", ["Rank", "Discovered", "Published"])
    if order == "Discovered":
        picks.sort(key=lambda x: discoveries.get(x.match.job.job_id, ""), reverse=True)
    if order == "Published":
        picks.sort(key=lambda x: str(x.match.job.posted_at or ""), reverse=True)
    limit = b.number_input("Result limit", 1, 1000, 100)
    size = c.selectbox("Page size", [5, 10, 25])
    st.caption(f"{len(picks)} matches · {len({x.match.job.company for x in picks})} employers")
    page = st.number_input("Page", 1, max(1, (min(limit, len(picks)) + size - 1) // size), 1)
    for pick in picks[:limit][(page - 1) * size : page * size]:
        m = pick.match
        j = m.job
        with st.expander(f"{pick.score} · {j.title} / {j.company} / {j.location or 'Unknown'}"):
            st.text(f"Base {m.score} · {m.location_status} · {j.attribution or j.source}")
            st.text(
                f"First seen in window {discoveries.get(j.job_id, '—')} · "
                f"Published {j.posted_at or 'unknown'}"
            )
            for why, delta in pick.reasons.items():
                st.text(f"{delta:+} {why}")
            if pick.note:
                st.text(pick.note)
            if j.application_url or j.source_url:
                st.link_button(
                    "Posting", str(j.application_url or j.source_url), key="url" + j.job_id
                )
            actions(journal, j, sorted(features(m)))


def render(page):
    state = st.session_state
    if "journal" not in state:
        state.journal = Journal()
        state.disk9 = False
    st.subheader(page)
    st.caption("Local private storage enabled" if state.disk9 else "Temporary session only")
    if st.button(
        "Close private store"
        if state.disk9
        else "Open persistent private store (replaces temporary session)"
    ):
        replacement = Journal() if state.disk9 else Journal.local()
        state.journal.db.close()
        state.journal = replacement
        state.pop("track_id", None)
        state.disk9 = not state.disk9
        state.revision9 = state.get("revision9", 0) + 1
        st.rerun()
    journal = state.journal
    rows = journal.current()
    if page == "Preferences":
        preferences(journal)
    elif page == "Applications":
        tracker(journal, rows)
    else:
        dashboard(journal, rows)
    with st.expander("Review or undo activity"):
        for row in journal.events():
            st.text(f"{row['at']} / {row['id']} / {row['stage'] or row['action']}")
            if st.button("Undo", key="undo" + str(row["seq"])):
                journal.undo(row["seq"])
                st.rerun()
