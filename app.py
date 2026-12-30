"""Local Streamlit entry point with optional private evidence storage."""

import os

import streamlit as st

from career_agent import results as browse
from career_agent import storage
from career_agent.profile import parse, read_upload
from career_agent.taxonomy import IMPLIED

st.set_page_config(page_title="CareerAgent | Local matches", layout="wide")
st.title("CareerAgent")
count, sources, revision = storage.overview()
st.caption(f"{count:,} indexed openings  /  Local matching")
if not count:
    st.info("Populate your local index with uv run --locked career-ingest before matching.")

page = st.sidebar.radio(
    "Mode",
    [
        "Matching",
        "Agent Mode",
        "Personal Knowledge Base",
        "Evidence Review",
        "Application Preparation",
        "Daily dashboard",
        "Preferences",
        "Applications",
        "AI evaluation",
        "Analyze My Fit",
    ],
    key="navigation",
)
if page == "Analyze My Fit":
    from career_agent.fit_ui import render

    render()
    st.stop()
if page == "AI evaluation":
    from career_agent.llm.ui import render

    render()
    st.stop()
if page in ("Daily dashboard", "Preferences", "Applications"):
    from career_agent.dashboard import render

    render(page)
    st.stop()
if page not in ("Matching", "Agent Mode"):
    try:
        from career_agent.application_ui import render
    except ImportError:
        st.error("Install with uv sync --locked --extra ui --extra preparation")
    else:
        render(page)
    st.stop()
if page == "Agent Mode":
    try:
        from career_agent.agent_ui import render
    except ImportError:
        st.error("Install Agent Mode with uv sync --locked --extra ui --extra agent")
    else:
        render()
    st.stop()

with st.expander("Index coverage and refresh history"):
    successful = [s for s in sources if s["enabled"] and s["success"]]
    st.caption(
        f"{len(successful)} enabled sources with a successful refresh. "
        "Times are UTC. Refresh from a terminal with uv run --locked career-ingest."
    )
    st.dataframe(sources, hide_index=True)
with st.sidebar:
    st.header("Retrieval")
    exhaustive = st.radio("Local matching", ["Bounded", "Exhaustive"]) == "Exhaustive"
    pass_size = st.number_input(
        "Postings per retrieval pass",
        1,
        2000,
        min(2000, max(1, int(os.getenv("CAREER_PASS_SIZE") or 500))),
        disabled=exhaustive,
    )
    pool = st.number_input("Semantic reranking pool", 1, 2000, 500)
    st.caption(
        "Exhaustive scans every active posting. Semantic scoring only reranks "
        "the selected number of strongest lexical matches when enabled."
    )


def opening(item):
    j = item.job
    key = j.job_id
    state = marks.get(key)
    with st.container(border=True):
        details, score = st.columns([5, 1])
        details.text(f"{j.title} | {j.company}")
        details.text(f"{j.location or 'Location unknown'} | {item.location_status}")
        details.caption(f"{j.source} / {j.posted_at.date() if j.posted_at else 'Date unknown'}")
        score.metric("Relevance", f"{item.score}/100")
        from career_agent.fit_ui import link

        link(j, "matching" + key)
        st.text("Matched: " + (", ".join(item.matched_skills) or "No skill overlap detected"))
        if item.missing_requirements:
            st.text("Check eligibility: " + " / ".join(item.missing_requirements))
        if item.preferred_qualifications:
            st.text("Preferred: " + " / ".join(item.preferred_qualifications))
        if st.toggle("Description and scoring", key="details" + key):
            full = storage.detail(key)
            st.text((full and full.description) or "No indexed description available.")
            st.json(item.points)
            st.text("Other mentions: " + (", ".join(item.other_skills_mentioned) or "None"))
        if j.source_url:
            label = (j.attribution or "View posting").split(" - https://", 1)[0]
            if j.source == "jobicy":
                label = "View and apply on Jobicy"
            st.link_button(label, str(j.source_url), key="src" + key)
        if j.application_url and j.application_url != j.source_url:
            st.link_button("Application page", str(j.application_url), key="apply" + key)
        a, b = st.columns(2)
        a.button(
            "Unsave" if state == "saved" else "Save",
            key="save" + key,
            on_click=storage.mark,
            args=(key, None if state == "saved" else "saved"),
        )
        b.button(
            "Restore" if state == "dismissed" else "Dismiss",
            key="dismiss" + key,
            on_click=storage.mark,
            args=(key, None if state == "dismissed" else "dismissed"),
        )


def values(raw):
    return [x.strip() for x in raw.split(",") if x.strip()]


with st.form("match"):
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Your resume")
        text = st.text_area(
            "Paste text", height=200, placeholder="Skills, projects, experience and education"
        )
        file = st.file_uploader(
            "Or upload a text PDF or DOCX (5 MB maximum)", type=["pdf", "docx"]
        )
    with right:
        st.subheader("Preferences")
        roles = st.text_input(
            "Roles, separated by commas", "Backend developer, Software engineer"
        )
        places = st.text_input("Locations, separated by commas", "India")
        level = st.selectbox("Experience level", ["entry", "intern", "experienced", "any"])
        semantic = st.checkbox("Use local semantic similarity if available")
    submit = st.form_submit_button("Find matches", type="primary", disabled=not count)
if submit:
    if file and text.strip():
        st.error("Choose either pasted text or an upload.")
        st.stop()
    try:
        profile = parse(
            read_upload(file.name, file.getvalue()) if file else text,
            values(roles),
            values(places),
            level,
        )
        st.session_state["draft"] = profile
        st.session_state["revision"] = st.session_state.get("revision", 0) + 1
    except ValueError:
        st.error("Check document format and preferences.")
        st.stop()
if "draft" in st.session_state:
    profile = st.session_state.draft

    def field(label, items):
        return values(st.text_input(label, ", ".join(items)))

    def status(label, current):
        choices = [None, True, False]
        return st.selectbox(
            label,
            choices,
            index=choices.index(current),
            format_func=lambda v: {None: "Unknown", True: "Yes", False: "No"}[v],
        )

    with (
        st.expander("Review and correct evidence", expanded=True),
        st.form(f"edit-{st.session_state.revision}"),
    ):
        updates = dict(
            skills=field("Evidenced skills", profile.skills),
            qualifications=field("Qualifications", profile.qualifications),
            years=st.number_input(
                "Years of experience (blank if unknown)", 0.0, 80.0, value=profile.years
            ),
            graduation_year=st.number_input(
                "Graduation year", 1950, 2100, value=profile.graduation_year
            ),
            enrolled=status("Currently enrolled", profile.enrolled),
            internship_available=status(
                "Available for internship", profile.internship_available
            ),
        )
        st.form_submit_button("Update ranking")
    try:
        updates["inferred_skills"] = sorted(
            {IMPLIED[x] for x in updates["skills"] if x in IMPLIED} - set(updates["skills"])
        )
        profile = type(profile).model_validate({**profile.model_dump(), **updates})
        st.session_state["reviewed"] = profile
        results = browse.cached(
            st.session_state, profile, revision, exhaustive, pass_size, pool if semantic else 0
        )
    except ValueError:
        st.error(
            "Check the text, file format, size and preferences. Scanned PDFs need pasted text."
        )
        st.stop()
    with st.expander("Review extracted evidence and suggestions"):
        st.json(profile.model_dump())
    marks = storage.markers()
    with st.sidebar:
        st.header("Filter matches")
        view = st.radio("List", ["All", "Saved", "Dismissed"], horizontal=True)
        score = st.slider("Minimum score", 0, 100, 0)
        days = st.selectbox(
            "Posted within",
            [0, 1, 7, 14, 30],
            format_func=lambda n: f"{n} days" if n else "Any date including unknown",
        )
        stage = st.selectbox("Job type", ["All", "Internship", "Entry-level"])
        senior = st.checkbox("Exclude senior jobs", value=True)
        remote = st.checkbox("Remote only")
        geo = st.multiselect(
            "Geographic eligibility", sorted({m.location_status for m in results.matches})
        )
        employers = st.multiselect(
            "Employers", sorted({m.job.company for m in results.matches})
        )
        providers = st.multiselect("Providers", sorted({m.job.source for m in results.matches}))
    st.subheader("Ranked opportunities")
    a, b = st.columns([3, 1])
    diversity = a.selectbox(
        "Employer diversity",
        ["Pure relevance", "Max 1", "Max 2", "Max 5", "Group by employer"],
        index=1,
    )
    cap = {"Pure relevance": 0, "Max 1": 1, "Max 2": 2, "Max 5": 5, "Group by employer": 1}[
        diversity
    ]
    size = b.selectbox("Results per page", [10, 25, 50, 100], index=1)
    filtered = browse.select(
        results.matches,
        marks,
        view=view,
        score=score,
        days=days,
        level=stage,
        exclude_senior=senior,
        remote_only=remote,
        geography=geo,
        employers=employers,
        providers=providers,
    )
    main, groups = browse.diversify(filtered, cap)
    total = sum(map(len, groups.values()))
    pages = max(1, (len(main) + size - 1) // size)
    number = st.number_input(f"Page of {pages}", 1, pages, 1)
    shown = browse.page(main, size, number)
    st.caption(
        f"{results.evaluated:,} job postings evaluated / {results.eligible:,} passed "
        f"location and level checks / {len(results.matches):,} role or skill matches / "
        f"{results.mode}"
    )
    st.write(
        f"**{total:,} matching jobs** across **{len(groups):,} employers** after filters. "
        f"Showing {len(shown)} of {len(main)} ranked entries."
    )
    st.caption(
        "Saved and dismissed lists follow your profile and filters. "
        "Eligibility estimates do not establish work authorization."
    )
    if not shown:
        st.info("No matches. Try broader filters or exhaustive retrieval.")
    expanded = set()
    for item in shown:
        company = item.job.company
        label = company.casefold()
        group = groups[label]
        if diversity == "Group by employer":
            st.text(f"{company} ({len(group)} openings)")
        opening(item)
        if cap and len(group) > cap and label not in expanded:
            expanded.add(label)
            extra = group[cap:]
            if st.checkbox(f"Show {len(extra)} additional openings", key="more" + label):
                with st.expander("Other openings at this employer", expanded=True):
                    num = st.number_input(
                        "Additional page", 1, (len(extra) + 9) // 10, 1, key="extra" + label
                    )
                    for other in browse.page(extra, 10, num):
                        opening(other)
