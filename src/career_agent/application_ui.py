"""Session-local evidence review and explicitly approved downloads."""

import asyncio
import hashlib
import re
from io import BytesIO
from uuid import uuid4

import streamlit as st
from docx import Document

from . import storage
from .evidence import SECTIONS, Library
from .preparation import KINDS, QUESTIONS, Request, prepare
from .profile import read_upload
from .retrieval import retrieve


def export_docx(text):
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(re.sub(r"[\x00-\x08\x0b-\x1f]", "", line))
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def clear_draft():
    edit_id = st.session_state.pop("edit_id", None)
    if edit_id:
        st.session_state.pop(edit_id, None)
    for key in ("application", "approval", "app_context"):
        st.session_state.pop(key, None)


def changed():
    clear_draft()
    st.session_state.pop("fit_preview", None)
    st.session_state.pop("fit_result", None)
    st.session_state.kb_version = uuid4().hex
    st.rerun()


def knowledge(lib):
    st.info(
        "Import starts unverified. Only excerpts you mark verified can enter a draft. "
        "Remove contact details and sensitive data before verification."
    )
    with st.form("add-" + st.session_state.kb_version, clear_on_submit=True):
        section = st.selectbox("Section", SECTIONS, index=SECTIONS.index("resume"))
        raw = st.text_area("Paste resume text or add a fact", height=180)
        file = st.file_uploader("Or choose a PDF or DOCX", type=["pdf", "docx"])
        if st.form_submit_button("Import for review"):
            if bool(file) == bool(raw.strip()):
                st.warning("Supply one document or one text entry.")
                return
            try:
                source = (
                    file.name.rsplit(".", 1)[-1].lower()
                    if file
                    else ("text" if section == "resume" else "manual")
                )
                text = read_upload(file.name, file.getvalue()) if file else raw
                count = len(lib.ingest(text, source, section))
                st.session_state.import_count = count
                changed()
            except ValueError:
                st.error("Use readable text, PDF or DOCX up to 5 MB and 100,000 characters.")
    if "import_count" in st.session_state:
        st.success(
            f"Added {st.session_state.pop('import_count')} records. Open Evidence Review."
        )
    if st.button("Rebuild search index"):
        lib.reindex()
        st.success("Search index rebuilt. Missing vectors are computed on demand.")
    if st.checkbox("Delete all evidence, vectors and the current application draft"):
        if st.button("Confirm deletion"):
            lib.clear()
            changed()


def review(lib, records):
    if not records:
        st.info("Add records in Personal Knowledge Base first.")
        return
    query = st.text_input("Find evidence")
    if query:
        hits, mode = retrieve(lib, query, verified=False, limit=20)
        st.caption(f"Retrieval method · {mode}")
        lookup = {e.id: e for e in records}
        records = [lookup[h.eid] for h in hits]
        if not records:
            st.info("No matching evidence.")
            return
    record = st.selectbox(
        "Record",
        records,
        format_func=lambda e: f"{e.section} · {e.status} · {e.original[:60]} · {e.id[:6]}",
    )
    st.text(
        f"Evidence {record.id}\nDocument {record.document} · {record.source}\n"
        f"Created {record.created} · Updated {record.modified}"
    )
    st.caption("Verified means you checked this statement. No external verification occurs.")
    with st.form(record.id + record.modified):
        section = st.selectbox("Section", SECTIONS, index=SECTIONS.index(record.section))
        text = st.text_area("Evidence", record.original, height=160)
        states = ["unverified", "verified", "inferred"]
        status = st.selectbox("Status", states, index=states.index(record.status))
        confirm = st.checkbox(
            "I confirm this exact text is accurate and suitable for local drafting"
        )
        if st.form_submit_button("Save correction"):
            if not text.strip() or len(text) > 100000:
                st.warning("Check the text length.")
            elif status == "verified" and not confirm:
                st.warning("Confirm the text or leave it unverified.")
            else:
                import sqlite3

                try:
                    lib.put(
                        record.model_copy(
                            update={"original": text, "status": status, "section": section}
                        )
                    )
                    changed()
                except sqlite3.IntegrityError:
                    st.warning("Duplicate evidence in this document.")
    if st.checkbox(
        "Delete evidence and invalidate the current draft", key="remove" + record.id
    ):
        if st.button("Delete this record"):
            lib.remove(eid=record.id)
            changed()
        if st.button("Delete entire source document"):
            lib.remove(document=record.document)
            changed()


def applications(lib, records):
    state = st.session_state
    jobs = {}
    if queued := state.get("prepare_job"):
        jobs[queued.job_id] = queued
    if "answer" in state:
        jobs.update({m.job.job_id: m.job for m in state.answer.final})
    if "rank_result" in state:
        jobs.update({m.job.job_id: m.job for m in state.rank_result.matches[:200]})
    if jobs:
        key = st.selectbox(
            "Recommended job",
            list(jobs),
            format_func=lambda i: f"{jobs[i].company} · {jobs[i].title} · {i}",
        )
    else:
        key = ""
        st.info("Run Matching or Agent Mode, or paste an indexed ID below.")
    key = st.text_input("Override with indexed job ID").strip() or key
    job = storage.detail(key) if key else None
    if not job or job.source == "sample":
        if key:
            st.warning("Select an active indexed job.")
        return
    with st.expander("Stored posting"):
        st.text(job.description or "No description available.")
    kind = st.selectbox("Prepare", KINDS)
    question = ""
    if kind == "Screening answer":
        st.caption(
            "Only these technical questions can be drafted. Other questions need your input."
        )
        question = st.selectbox("Question", [*QUESTIONS, "Other — answer manually"])
    mode = st.radio("Retrieval", ["hybrid", "bm25"], horizontal=True)
    context = (
        key,
        kind,
        question,
        mode,
        job.model_dump_json(),
        [(e.id, e.modified) for e in records],
    )
    if state.get("app_context") != context:
        clear_draft()
        state.app_context = context
    st.caption(
        "Generate sends selected verified excerpts only to local Ollama. "
        "Review every statement before exporting."
    )
    a, b = st.columns(2)
    analyze = a.button("Analyze requirements")
    generate = b.button("Generate draft", type="primary")
    if analyze or generate:
        clear_draft()
        state.app_context = context
        state.edit_id = uuid4().hex
        log = st.empty()

        def update(e):
            log.text(f"{e['node']} · {e['ms']} ms · {e['retrieved']} excerpts")

        try:
            state.application = asyncio.run(
                prepare(
                    Request(key, lib, kind, question, mode), generate=generate, progress=update
                )
            )
        except Exception:
            st.error("Preparation failed. Check the local model, evidence and job status.")
    if "application" not in state:
        return
    result = state.application
    if result.notice:
        st.warning(result.notice)
    st.caption(f"Retrieval · {result.retrieval or 'none'} · {result.seconds:.2f} seconds")
    with st.expander("Observed events"):
        st.dataframe(result.events, hide_index=True)
    st.subheader("Requirement evidence")
    st.caption(
        "References show skill mentions. Manually verify qualifications and eligibility."
    )
    if not result.requirements:
        st.info("No requirement information available.")
    for item in result.requirements:
        st.text(f"{item.category} · {item.text}")
        for skill, refs in item.references.items():
            st.text(skill + " · " + ", ".join(refs))
        if item.review:
            st.text(
                "Check manually · " + (", ".join(item.unsupported) or "insufficient evidence")
            )
    with st.expander("Retrieved supporting evidence"):
        for h in result.hits:
            st.text(f"{h.section} · {h.eid}\n{h.body}")
    for claim in result.rejected:
        st.warning("Excluded from draft · " + ", ".join(claim.flags))
        st.text(claim.text)
    if st.button("Discard analysis and draft"):
        clear_draft()
        st.rerun()
    if not result.text:
        return
    st.subheader("Review your draft")
    for c in result.claims:
        st.text(f"{', '.join(c.evidence_ids)} · {c.text}")
    edited = st.text_area("Editable draft", result.text, key=state.edit_id, height=280)
    if edited != result.text:
        st.warning("Your edits are unvalidated. Original citations do not cover changes.")
    fingerprint = hashlib.sha256(edited.encode()).hexdigest()
    if state.get("approval") != fingerprint:
        state.pop("approval", None)
        if st.button(
            "I reviewed every statement and approve this version", disabled=not edited.strip()
        ):
            state.approval = fingerprint
    if state.get("approval") == fingerprint:
        st.download_button(
            "Download Markdown", edited.encode(), "application.md", "text/markdown"
        )
        st.download_button(
            "Download DOCX",
            export_docx(edited),
            "application.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )


def render(page):
    state = st.session_state
    st.subheader(page)
    if "kb" not in state:
        state.kb = Library()
        state.persist = False
        state.kb_version = uuid4().hex
    with st.sidebar:
        st.caption("Storage · " + ("Local SQLite" if state.persist else "Session memory"))
        with st.expander("Change evidence storage"):
            st.write(
                "Switching clears session-only records and drafts. Saved evidence "
                "remains on disk until explicitly deleted. SQLite is not encrypted."
            )
            if st.button(
                "Use memory only" if state.persist else "Open or create local database"
            ):
                new = Library(not state.persist)
                state.kb.db.close()
                state.kb = new
                state.persist = not state.persist
                changed()
    records = state.kb.records()
    st.caption(
        f"{len(records)} records · {sum(e.status == 'verified' for e in records)} verified"
    )
    if page == "Personal Knowledge Base":
        knowledge(state.kb)
    elif page == "Evidence Review":
        review(state.kb, records)
    else:
        applications(state.kb, records)
