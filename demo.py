"""Local fit checker with a separate fictional model comparison."""

import asyncio
from contextlib import closing

import httpx
import streamlit as st

from career_agent.evidence import Evidence, Library
from career_agent.fit import analyze, lines, packet, resolve, shortlist
from career_agent.llm.base import LOCAL
from career_agent.llm.quotas import Ledger
from career_agent.llm.router import Router
from career_agent.models import Job
from career_agent.personal import Preferences
from career_agent.profile import Profile


async def compare(request, profile, prefs):
    ledger = Ledger()
    with closing(ledger.db):
        async with httpx.AsyncClient(trust_env=False) as client:
            router = Router(client, ledger, "LOCAL_ONLY")
            return (await analyze([request], profile, prefs, router))[0]


st.set_page_config(page_title="CareerAgent · Check a job", layout="centered")
st.title("What can I show this employer?")
st.caption("CareerAgent by Raashid Tai · Check one posting against your experience")
own = (
    st.radio(
        "Choose a starting point",
        ["Use my own posting", "Try a fictional example"],
        horizontal=True,
    )
    == "Use my own posting"
)

if own:
    st.info(
        "Paste only the relevant lines. This check runs in memory on the Streamlit "
        "server without calling an AI provider. Use your own computer for private text."
    )
    description = st.text_area(
        "Job requirements",
        max_chars=12000,
        height=150,
        placeholder="Paste the employer’s requirements, one per line.",
    )
    evidence = st.text_area(
        "Experience you can back up",
        max_chars=6000,
        height=140,
        placeholder="Paste a few resume or project bullets, one per line.",
    )
    selected = list(dict.fromkeys(t.strip() for t in evidence.splitlines() if t.strip()))
    if not description.strip() or not selected:
        st.info(
            "Add both a job description and at least one experience bullet to see a comparison."
        )
        st.caption(
            "For job discovery, resume uploads and application tracking, start the full app."
        )
        st.code("uv run --locked --all-extras streamlit run app.py", language="shell")
        st.stop()
    if len(selected) > 30:
        st.warning("Choose up to 30 experience bullets for this quick check.")
        st.stop()
else:
    facts = ["Built a Python API.", "Wrote PostgreSQL queries.", "Deployed an API to AWS."]
    left, right = st.columns(2)
    with left:
        st.subheader("Backend intern")
        st.caption("Lantern Finch Labs · Fictional opening")
        mandatory = st.toggle("Make AWS mandatory")
        description = "Python required.\nPostgreSQL required.\n" + (
            "AWS required." if mandatory else "AWS preferred."
        )
        st.text(description)
    with right:
        st.subheader("Example experience")
        st.caption("Only checked statements count as evidence.")
        selected = [fact for i, fact in enumerate(facts) if st.checkbox(fact, value=i < 2)]
    if not selected:
        st.info(
            "Select at least one example above. Without evidence there is no fit to assess."
        )
        st.stop()

job = Job(
    job_id="job-001",
    company="Pasted posting" if own else "Lantern Finch Labs",
    title="Position" if own else "Backend intern",
    description=description,
)
rows = lines(description)
if len(rows) > 60:
    st.warning("Paste the main requirements only, up to 60 statements.")
    st.stop()
library = Library()
with closing(library.db):
    for i, fact in enumerate(selected, 1):
        library.put(Evidence(id=f"E{i}", original=fact, status="verified"))
    hits, _ = shortlist(library, rows, mode="bm25")

profile, prefs = Profile(), Preferences()
baseline = resolve(packet(job, "pasted", rows, hits), profile, prefs, [])
if not baseline.findings:
    st.warning("No clear requirements detected. Try short lines such as “Python required.”")
    st.stop()
required = [f for f in baseline.findings if f.requirement.priority == "mandatory"]
gaps = [f for f in required if f.relation != "direct"]
supported = [f for f in baseline.findings if f.relation == "direct"]
st.subheader(baseline.recommendation if not own else "What your bullets support")
if required:
    st.write(f"**{len(required) - len(gaps)} of {len(required)} required items** supported.")
else:
    st.info("No explicit must-haves recognized. Check the original posting for conditions.")
if gaps:
    st.warning(
        "Check this requirement first. If you have a relevant project, add a bullet "
        "describing exactly what you did."
    )
    st.text(gaps[0].requirement.text)
elif supported and required:
    st.success("Lead with the matching work below. A preferred skill is a bonus.")
if not own and not mandatory and facts[2] not in selected:
    st.info("AWS is optional here. Toggle “Make AWS mandatory” to see why that matters.")
st.caption(
    "This quick check looks for evidence in the text you provided. It cannot determine "
    "proficiency, eligibility or hiring odds. Review any conditions it missed."
)
labels = {
    "direct": "Supported",
    "missing": "No supporting example found",
    "partial": "Partly supported",
    "transferable": "Related experience",
    "review": "Check with the employer",
    "contradicted": "Conflicting evidence",
}
for item in baseline.findings:
    st.divider()
    st.markdown(f"**{labels[item.relation]}** · {item.requirement.priority.capitalize()}")
    st.text(item.requirement.text)
    for hit in item.evidence:
        st.text(f"Your evidence · {hit.body}")
    if item.relation == "missing":
        st.caption("No matching passage found. This leaves your experience unknown.")
    elif item.relation != "direct":
        st.text(item.explanation)
if own:
    st.stop()
with st.expander("How does the local AI compare?"):
    st.write(
        f"Optional · {LOCAL} · Two local calls can take 30 seconds or more. "
        "The model suggests a match. Only checked evidence can justify a direct match."
    )
    if st.button("Compare with local model"):
        request = packet(job, "pasted", rows, hits, LOCAL, LOCAL, synthetic=True)
        with st.spinner("Checking the fictional example with local Ollama…"):
            report = asyncio.run(compare(request, profile, prefs))
        st.caption(f"After evidence checks · {report.recommendation} · {report.elapsed:.2f} s")
        if report.warnings:
            st.info("Check the posting for priorities the model could not confirm.")
        for item in report.findings:
            st.text(item.requirement.text)
            st.write(labels[item.relation])
            for flag in item.review:
                st.text(flag)
        with st.expander("Technical details"):
            for warning in report.warnings:
                st.text(warning)
            for item in report.findings:
                st.text(
                    f"Line {item.requirement.line} · Model suggestion: "
                    f"{item.model_proposal or 'Unavailable'}"
                )
