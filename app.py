"""Local-only Streamlit entry point. No remote discovery or profile persistence."""

import streamlit as st

from career_agent import storage
from career_agent.matching import rank
from career_agent.profile import parse, read_upload
from career_agent.taxonomy import IMPLIED

st.set_page_config(page_title="CareerAgent | Local matches", layout="wide")
st.title("CareerAgent")
with storage.connect() as db:
    count = storage.totals(db)["indexed"]
st.caption(f"{count:,} indexed openings  /  Local matching  /  No resume saved")
if not count:
    st.info("Populate your local index with uv run --locked career-ingest before matching.")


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
        results = rank(profile, 10, semantic)
    except ValueError:
        st.error(
            "Check the text, file format, size and preferences. Scanned PDFs need pasted text."
        )
        st.stop()
    with st.expander("Review extracted evidence and suggestions"):
        st.json(profile.model_dump())
    st.subheader("Ranked opportunities")
    st.caption(
        f"{results.evaluated} candidates reviewed / {results.ranking}. "
        "Location and skill overlap do not establish work authorization."
    )
    if not results.matches:
        st.info("No matching listings. Try broader roles or locations.")
    for item in results.matches:
        job = item.job
        with st.container(border=True):
            details, score = st.columns([5, 1])
            details.text(f"{job.title} | {job.company}")
            details.text(f"{job.location or 'Location unknown'} | {item.location_status}")
            score.metric("Relevance", f"{item.score}/100")
            st.text(
                "Matched: " + (", ".join(item.matched_skills) or "No skill overlap detected")
            )
            if item.missing_requirements:
                st.warning("Check eligibility: " + " / ".join(item.missing_requirements))
            if item.preferred_qualifications:
                st.text("Preferred (no penalty): " + " / ".join(item.preferred_qualifications))
            with st.expander("Score breakdown and other skills"):
                st.json(item.points)
                st.text(", ".join(item.other_skills_mentioned) or "None identified")
            if job.source_url:
                st.link_button(job.attribution or "View posting", str(job.source_url))
            if job.application_url and job.application_url != job.source_url:
                st.link_button("Application page", str(job.application_url))
