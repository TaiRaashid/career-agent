"""Explicit selection and one-shot review for fit reports."""

import asyncio
import json
from contextlib import closing
from hashlib import sha256
from time import monotonic

import httpx
import streamlit as st

from . import fit, matching, storage
from .dashboard import navigate
from .evidence import ROOT
from .llm.base import GOOGLE, GROQ, LOCAL, MODELS
from .llm.quotas import Ledger
from .llm.router import Router, payload
from .models import Job, JobSummary
from .personal import Preferences
from .profile import Profile, skills


def choose_job(job_id):
    st.session_state.fit_selected = job_id
    navigate("Analyze My Fit")


def link(job, key):
    st.button("Analyze My Fit", key="fit-" + key, on_click=choose_job, args=(job.job_id,))


def select_jobs():
    state = st.session_state
    chosen = state.get("fit_selected")
    mode = st.radio("Job source", ["Indexed shortlist", "Pasted description"], horizontal=True)
    if mode == "Pasted description":
        body = st.text_area("Job description", max_chars=30000)
        if not body.strip():
            return [], "pasted"
        return [
            Job(
                job_id="job-000", company="Unverified", title="Pasted vacancy", description=body
            )
        ], "pasted"
    jobs = {}
    if "journal" in state:
        for row in state.journal.events():
            jobs[row["id"]] = JobSummary.model_validate_json(row["snapshot"])
    for key in ["rank_result", "answer"]:
        if key in state:
            for m in state[key].final if key == "answer" else state[key].matches[:200]:
                jobs[m.job.job_id] = m.job
    extra = st.text_input("Add indexed job ID").strip()
    for key in (chosen, extra):
        if key and (j := storage.detail(key)):
            jobs[key] = j
        elif key:
            st.warning(
                "A selected job is no longer active. Tracker history is still available."
            )
    ids = st.multiselect(
        "Select up to five active jobs",
        list(jobs),
        default=[i for i in dict.fromkeys((chosen, extra)) if i in jobs],
        format_func=lambda k: f"{jobs[k].company} / {jobs[k].title} / {k}",
        max_selections=5,
    )
    active = [storage.detail(k) for k in ids]
    if any(j is None for j in active):
        st.warning("Remove expired or inactive jobs to continue.")
        return [], "indexed"
    return active, "indexed"


def show_report(report):
    st.subheader(report.recommendation)
    from collections import Counter

    counts = Counter(f.relation for f in report.findings)
    st.caption(" · ".join(f"{count} {label}" for label, count in counts.items()))
    if not report.conflicts:
        st.caption("No explicit conflict detected. Eligibility is unconfirmed.")
    for reason in report.reasons:
        st.text(reason)
    for warning in report.warnings:
        st.warning(warning)
    emphasis = {}
    for finding in report.findings:
        r = finding.requirement
        with st.expander(f"{r.line} · {r.kind} / {r.priority} · {finding.relation}"):
            st.text("Employer passage · " + r.text)
            st.text(finding.explanation)
            if finding.model_proposal:
                st.caption("Model proposal before local checks · " + finding.model_proposal)
            for h in finding.evidence:
                st.text(f"[{h.eid}] {h.section} · {h.body}")
                if finding.relation in ("direct", "partial", "transferable"):
                    emphasis[h.eid] = (h, finding.relation)
            for flag in finding.review:
                st.warning(flag)
            st.caption("Suggested interview preparation")
            st.text(finding.question)
    st.markdown("**Project and experience talking points**")
    for key, (hit, relation) in list(emphasis.items())[:6]:
        st.text(f"{relation} · {hit.section} [{key}] {hit.body}")
        st.caption(
            "Emphasize only verified work. Skills mentioned here: "
            + (", ".join(skills(hit.body)) or "none recognized")
        )
    if not emphasis:
        st.caption("No supported talking points in the selected evidence.")
    st.markdown("**Technical gaps and screening concerns**")
    st.caption("Missing support does not establish missing ability.")
    for gap in report.gaps:
        st.text(gap)
    for f in report.findings:
        if f.review or f.relation == "review":
            st.text("Clarify · " + f.requirement.text)
    st.caption(
        f"Model and validation time {report.elapsed:.2f} s · "
        "Interview prompts are suggestions, not employer statements."
    )
    if report.calls:
        st.dataframe(report.calls, hide_index=True)
    else:
        st.caption("Local rules · no model calls")


async def run_batch(packets, profile, prefs, consent):
    ledger = Ledger(ROOT / "llm.sqlite3")
    with closing(ledger.db):
        async with httpx.AsyncClient(trust_env=False) as client:
            router = Router(client, ledger, "CLOUD_APPROVED" if consent else "LOCAL_ONLY")
            return await fit.analyze(packets, profile, prefs, router, consent), ledger.stats()


def render():
    st.subheader("Analyze My Fit")
    st.caption("Advisory review · no score changes, document approvals or applications.")
    state = st.session_state
    jobs, origin = select_jobs()
    if not jobs:
        state.pop("fit_preview", None)
        state.pop("fit_result", None)
        st.info("Open a result, select indexed IDs or paste a job description.")
        return
    models = ["rules", LOCAL, GROQ[2], GROQ[0], GOOGLE[1], GROQ[1], GOOGLE[0]]
    extraction = st.selectbox("Requirement extraction", models)
    analysis = st.selectbox("Detailed fit analysis", models)
    cloud = any(MODELS[m] in ("groq", "google") for m in [extraction, analysis])
    profile = Profile()
    if "reviewed" in state and st.checkbox("Use reviewed Matching profile", True):
        profile = state.reviewed
        st.caption("Confirm used profile fields. Inferred skills are excluded.")
        st.json(profile.model_dump(exclude={"inferred_skills", "recommendations"}))
    records = []
    if "kb" in state and st.checkbox("Use verified Knowledge Base records", True):
        records = state.kb.records()
    prefs = Preferences()
    if "journal" in state and st.checkbox("Check my explicit preferences locally"):
        prefs = state.journal.preferences()
    st.caption(
        "Use Matching to review your profile and Evidence Review to verify supporting facts."
    )
    if not profile.skills and not any(e.status == "verified" for e in records):
        st.warning("Evidence is limited. You can still inspect the job requirements.")
    stamp = sha256(
        (
            profile.model_dump_json()
            + prefs.model_dump_json()
            + origin
            + "".join(j.model_dump_json(exclude={"retrieved_at"}) for j in jobs)
            + "".join(e.model_dump_json() for e in records)
            + extraction
            + analysis
        ).encode()
    ).hexdigest()
    if st.button("Prepare local evidence and preview", type="primary"):
        start = monotonic()
        lib = fit.library_for(records, profile)
        prepared = []
        with closing(lib.db):
            for job in jobs:
                rows = fit.lines(job.description or "")
                hits, mode = fit.shortlist(lib, rows)
                prepared.append((rows, hits, mode))
        state.fit_preview = (stamp, prepared, monotonic() - start)
        state.pop("fit_result", None)
    if "fit_preview" not in state or state.fit_preview[0] != stamp:
        state.pop("fit_preview", None)
        state.pop("fit_result", None)
        return
    packets = []
    st.caption(f"Local retrieval took {state.fit_preview[2]:.2f} s")
    for job, (rows, hits, mode) in zip(jobs, state.fit_preview[1], strict=True):
        st.text(
            f"{origin} · {job.title} / {job.company} · {mode} · {job.attribution or job.source}"
        )
        if job.source_url:
            st.link_button("Job source", str(job.source_url), key="source" + job.job_id)
        st.caption(
            f"{job.location or 'Location unknown'} · {job.posted_at or 'Publication unknown'}"
        )
        if origin == "indexed":
            match = matching.evaluate(profile, job)
            for source in ("rank_result", "answer"):
                if source in state:
                    original = (
                        state[source].final if source == "answer" else state[source].matches
                    )
                    prior = next((m for m in original if m.job.job_id == job.job_id), None)
                    if prior:
                        label = "Matching" if source == "rank_result" else "Agent"
                        st.caption(f"{label} original score {prior.score}/100")
            st.caption(
                f"Deterministic match {match.score}/100" if match else "No baseline match"
            )
        with st.expander("Original job description"):
            st.text(job.description or "No description provided")
        edits = {}
        if analysis not in ("rules", LOCAL):
            st.warning(
                "Cloud evidence is off by default. Select only reviewed, redacted fragments. "
                "Remove names, addresses and identifiers. Automated redaction is incomplete."
            )
            for h in hits[:6]:
                key = stamp + job.job_id + h.eid
                st.text(f"Local candidate excerpt [{h.eid}] · {fit.redact(h.body)[:260]}")
                if st.checkbox(f"Include {h.section} [{h.eid}]", key="share" + key):
                    edits[h.eid] = st.text_area(
                        "Keep a continuous excerpt or clear to remove",
                        fit.redact(h.body)[:260],
                        key="edit" + key,
                    )
                    if edits[h.eid] and edits[h.eid] not in fit.redact(h.body)[:260]:
                        st.warning("Only an exact excerpt can be cited. This edit is excluded.")
                else:
                    edits[h.eid] = ""
            edits.update({h.eid: "" for h in hits[6:]})
        p = fit.packet(job, origin, rows, hits, extraction, analysis, edits)
        for req in p.requests:
            provider = MODELS[req.model]
            estimate = (
                len(json.dumps(payload(req)[1], ensure_ascii=False).encode()) + req.output
            )
            st.text(
                f"{provider} / {req.model} · {req.task} · conservative token budget {estimate}"
            )
            st.caption("Exact outgoing content including candidate facts by temporary number")
            st.json(payload(req)[1], expanded=True)
            st.code(req.messages[-1].content, language="json")
        packets.append(p)
    signature = [p.fingerprint() for p in packets]
    digest = sha256((stamp + str(signature)).encode()).hexdigest()
    if cloud:
        st.info(
            "Check the complete job and fact text above. Withhold approval for any "
            "personal, restricted or identifying content."
        )
        ledger = Ledger(ROOT / "llm.sqlite3")
        with closing(ledger.db):
            st.dataframe(ledger.stats(), hide_index=True)
    consent = not cloud or st.checkbox(
        "I reviewed these exact requests and authorize sending "
        "the displayed redacted data to the selected providers for this analysis",
        key=digest,
    )
    if st.button("Analyze selected jobs", disabled=not consent):
        reports, usage = asyncio.run(
            run_batch(packets, profile, prefs, signature if cloud else None)
        )
        state.fit_result = (digest, reports, usage)
    if state.get("fit_result", (None,))[0] == digest:
        for job, report in zip(jobs, state.fit_result[1], strict=True):
            st.text(job.company + " / " + job.title)
            show_report(report)
            if origin == "indexed":
                st.button(
                    "Prepare application",
                    key="write" + job.job_id,
                    on_click=navigate,
                    args=("Application Preparation", job),
                )
        with st.expander("Rolling quota usage"):
            st.dataframe(state.fit_result[2], hide_index=True)
