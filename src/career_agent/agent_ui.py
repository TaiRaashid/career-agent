"""Streamlit keeps the worker and private results in this session only."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from threading import Event

import streamlit as st
from pydantic import ValidationError

from .agent import Planner, Settings, run
from .profile import read_upload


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
    kwargs = dict(goal=goal, config=config)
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
    if st.button("Start agent", disabled="worker" in state, type="primary"):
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
            st.caption("Deterministic fallback used" if s.fallback else "Local agent run")
            for error in s.errors:
                st.warning(error)
            for action in s.strategy:
                st.text(f"{action.tool} · {action.query}")
            for i, m in enumerate(s.final, 1):
                j = m.job
                with st.container(border=True):
                    st.text(f"{i}. {j.company} | {j.title} | {m.score}/100")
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
