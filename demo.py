"""Interactive, synthetic example of the real fit pipeline. Run with Streamlit."""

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


st.set_page_config(page_title="CareerAgent · Try a job match", layout="centered")
st.title("CareerAgent")
st.caption("Interactive demo by Raashid Tai · Fictional candidate and employer · Session only")
st.header("Would you apply for this internship?")
st.write("Change the evidence and see which requirements you can support.")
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
    st.subheader("Verified experience")
    selected = [fact for i, fact in enumerate(facts) if st.checkbox(fact, value=i < 2)]
job = Job(
    job_id="job-001",
    company="Lantern Finch Labs",
    title="Backend intern",
    description=description,
)
library = Library()
with closing(library.db):
    for i, fact in enumerate(facts):
        if fact in selected:
            library.put(Evidence(id=f"E{i + 1}", original=fact, status="verified"))
    rows = lines(description)
    hits, _ = shortlist(library, rows, mode="bm25")

profile, prefs = Profile(), Preferences()
baseline = resolve(packet(job, "pasted", rows, hits), profile, prefs, [])
st.subheader(baseline.recommendation)
st.caption("Local rules and BM25 search. Missing evidence means the skill is unconfirmed.")
for item in baseline.findings:
    st.write(f"**{item.requirement.text}** · {item.relation.capitalize()}")
    for hit in item.evidence:
        st.caption(f"{hit.eid} · {hit.body}")
st.info("Try making AWS mandatory, then add AWS deployment experience.")
st.subheader("Optional model comparison")
st.write(
    f"Compare the rules with **{LOCAL}** via local Ollama. "
    "Only the fictional example above is used. Up to two model calls."
)
if st.button("Compare with local model"):
    request = packet(job, "pasted", rows, hits, LOCAL, LOCAL, synthetic=True)
    with st.spinner("Checking the local model and comparing evidence…"):
        report = asyncio.run(compare(request, profile, prefs))
    for warning in report.warnings:
        st.warning(warning)
    st.caption(f"Reviewed result · {report.recommendation} · {report.elapsed:.2f} s")
    for item in report.findings:
        st.write(item.requirement.text)
        st.text(f"Model proposal: {item.model_proposal or 'Unavailable'}")
        st.text(f"After validation: {item.relation}")
