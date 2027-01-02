"""Single-user, same-origin web app. Optional cloud review, no profile persistence."""

import argparse
import asyncio
import json
import re
import secrets
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from time import monotonic

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import fit, matching, shortlisting, storage, structure
from .evidence import ROOT, Evidence, Library
from .llm.base import CLOUD_CHOICES, LOCAL, MODELS
from .llm.quotas import Ledger
from .llm.router import Router, approval, configured, payload
from .models import Job, JobId, Text
from .personal import Preferences
from .profile import Level, Profile, parse, read_upload
from .retrieval import Hit

DIST = Path(__file__).parent / "static"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


CLOUD_ENABLED = False
pending: dict[str, tuple[float, str]] = {}


def options():
    if not CLOUD_ENABLED:
        return {}
    return {m: MODELS[m] for m in CLOUD_CHOICES if configured(MODELS[m])}


class Check(BaseModel, extra="forbid", str_strip_whitespace=True):
    description: str = Field(min_length=1, max_length=30000)
    experience: str = Field(min_length=1, max_length=20000)
    model: str = "rules"
    approval: str | None = None


class Search(BaseModel, extra="forbid", str_strip_whitespace=True):
    query: str = Field(default="", max_length=150)
    location: str = Field(default="", max_length=100)
    offset: int = Field(default=0, ge=0, le=1000000)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host", "")
    if host.split(":")[0] not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Invalid host"}, 403)
    if request.method != "GET":
        if (
            request.headers.get("origin") != "http://" + host
            or request.headers.get("x-careeragent") != "1"
        ):
            return JSONResponse({"detail": "Use the local CareerAgent page."}, 403)
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 8 or int(size) > 5000000:
            return JSONResponse({"detail": "Use a file under 5 MB."}, 413)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    return JSONResponse({"detail": "Check the input length and fill in both fields."}, 422)


@app.post("/api/document")
async def document(request: Request):
    name = request.headers.get("x-document", "")
    try:
        text = await asyncio.to_thread(read_upload, name, await request.body())
    except ValueError as exc:
        raise HTTPException(
            422, "Use a text-based PDF or DOCX, or paste your experience."
        ) from exc
    if not text.strip() or len(text) > 20000:
        raise HTTPException(422, "Paste the relevant sections (up to 20,000 characters).")
    return {"text": text}


@app.get("/api/status")
def status():
    count, sources, _ = storage.overview()
    active = [s for s in sources if s["enabled"]]
    return {
        "cloud": options(),
        "model": LOCAL,
        "indexed": count,
        "last_success": max((s["success"] for s in active if s["success"]), default=None),
        "failed": sum(bool(s["error"]) for s in active),
    }


class Resume(BaseModel, extra="forbid", str_strip_whitespace=True):
    experience: str = Field(min_length=1, max_length=20000)


class Reviewed(Resume):
    vectors: bool = False
    model: str = "rules"
    approval: str | None = None
    skills: list[Text] = Field(max_length=60)
    roles: list[Text] = Field(max_length=6)
    locations: list[Text] = Field(max_length=8)
    level: Level


@app.post("/api/profile")
def profile(data: Resume):
    try:
        return parse(data.experience)
    except ValueError as exc:
        raise HTTPException(
            422, "Check your skill and preference lists or paste shorter text."
        ) from exc


def shortlist(data: Reviewed, *, baseline=False):
    candidate = profile(data).model_copy(
        update=data.model_dump(include={"roles", "skills", "locations", "level"})
    )
    if not candidate.skills:
        raise HTTPException(422, "Enter a skill before searching.")
    ranked = matching.rank(candidate, limit=50)
    pool = []
    seen = set()
    for match in ranked.matches:
        job = match.job
        key = (job.company.casefold(), job.title.casefold(), (job.location or "").casefold())
        if key in seen or job.source == "sample" or not match.matched_skills:
            continue
        intern = bool(re.search(r"\bintern(ship)?\b", job.title, re.I))
        if data.level in ("entry", "experienced") and intern:
            continue
        if data.level == "experienced" and re.search(matching.EARLY, job.title, re.I):
            continue
        seen.add(key)
        pool.append(match)
        if len(pool) == 20:
            break
    if baseline:
        return {"matches": pool[:3], "evaluated": ranked.evaluated}
    ordered, rows, method = shortlisting.reorder(pool, candidate, data.experience, data.vectors)
    picks = ordered[:3]
    with storage.connect() as db:
        checked = {
            m.job.job_id: row["seen"]
            for m in picks
            if (
                row := db.execute(
                    "SELECT seen FROM visible WHERE id=?", (m.job.job_id,)
                ).fetchone()
            )
        }
    return {
        "matches": picks,
        "evaluated": ranked.evaluated,
        "last_seen": checked,
        "mapping": {m.job.job_id: rows[m.job.job_id] for m in picks},
        "method": method,
    }


@app.post("/api/jobs")
def search(params: Search):
    try:
        page = storage.search(**params.model_dump(), limit=12)
    except sqlite3.OperationalError as exc:
        raise HTTPException(422, "Try a shorter search or check your local index.") from exc
    return page


@app.post("/api/detail")
def detail(job_id: JobId):
    job = storage.detail(job_id)
    if not job:
        raise HTTPException(404, "This posting is no longer active in the index.")
    return job


def prepare(data):
    rows = fit.lines(data.description)
    if len(rows) > 120:
        raise HTTPException(422, "Paste just the main requirements (up to 120 statements).")
    facts = structure.resume_sections(data.experience)
    if len(facts) > 300:
        raise HTTPException(422, "Select up to 300 lines from your experience.")
    job = Job(
        job_id="job-000", title="Posting", company="Unverified", description=data.description
    )
    local_index = []
    lib = Library()
    with closing(lib.db):
        for point in facts:
            fact = point.text
            if fit.SENSITIVE.search(fact) or fit.INJECT.search(fact):
                continue
            record = Evidence(
                id=f"E{point.source_line}",
                document="session",
                section=point.section,
                original=fact,
                status="verified",
            )
            lib.put(record)
            hit = Hit(
                eid=record.id,
                document=record.document,
                section=record.section,
                body=fact,
                hash=record.hash,
                status="verified",
            )
            local_index.append((hit, set(point.skills)))
        hits, _ = fit.shortlist(lib, rows, "bm25")
    model = data.model
    if model not in ("rules", LOCAL) and model not in options():
        raise HTTPException(403, "Model unavailable. Check your local settings.")
    task = fit.packet(job, "pasted", rows, hits, model, model)
    task.warnings = [w for w in task.warnings if not w.startswith("Fit uses only")]
    if task.requests:
        task.warnings.append(
            "Model sees selected excerpts. Local checks use all eligible resume lines."
        )
    return task, local_index


def authorize(data, requests, purpose):
    bodies = [payload(req)[1] for req in requests]
    stamp = sha256(
        (
            purpose
            + data.model_dump_json(exclude={"approval"})
            + json.dumps(bodies, sort_keys=True)
        ).encode()
    ).hexdigest()
    now = monotonic()
    for key, (expiry, _) in list(pending.items()):
        if expiry <= now:
            del pending[key]
    if not data.approval:
        token = secrets.token_urlsafe()
        if len(pending) >= 32:
            del pending[next(iter(pending))]
        pending[token] = (now + 300, stamp)
        return {
            "preview": bodies,
            "token": token,
            "model": data.model,
            "provider": MODELS[data.model],
        }
    if pending.pop(data.approval, (0, ""))[1] != stamp:
        raise HTTPException(409, "Inputs changed or approval expired. Preview again.")


@app.post("/api/shortlist")
async def ranked_shortlist(data: Reviewed):
    if data.model not in ("rules", LOCAL) and data.model not in options():
        raise HTTPException(403, "Model unavailable.")
    result = await asyncio.to_thread(shortlist, data)
    pool = result["matches"]
    if data.model == "rules":
        return result
    if len(pool) < 2:
        result["method"] += " · Need two openings for model comparison"
        return result
    try:
        req = shortlisting.comparison_request(data.model, pool, result["mapping"])
    except ValueError:
        result["method"] += " · Model request too long, kept local order"
        return result
    cloud = data.model != LOCAL
    if cloud:
        preview = authorize(data, [req], "rerank" + json.dumps([m.job.job_id for m in pool]))
        if preview:
            return preview
    ledger = Ledger(ROOT / "llm.sqlite3") if cloud else Ledger()
    with closing(ledger.db):
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
            router = Router(client, ledger, "CLOUD_APPROVED" if cloud else "LOCAL_ONLY")
            response = await router.run(req, reviewed=approval(req))
    ordered = shortlisting.apply_order(response, pool)
    if ordered:
        result["matches"] = ordered
        result["method"] += " · Ordered by " + data.model
    else:
        result["method"] += " · Model unavailable or invalid order, kept local order"
    return result


@app.post("/api/check")
async def check(data: Check):
    task, local_index = await asyncio.to_thread(prepare, data)
    cloud = data.model not in ("rules", LOCAL)
    consent = None
    if cloud:
        if not task.requests:
            raise HTTPException(422, "No suitable passages to send. Try local rules.")
        preview = authorize(data, task.requests, "fit")
        if preview:
            return preview
        consent = [task.fingerprint()]
    ledger = Ledger(ROOT / "llm.sqlite3") if cloud else Ledger()
    with closing(ledger.db):
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
            router = Router(client, ledger, "CLOUD_APPROVED" if consent else "LOCAL_ONLY")
            report = (
                await fit.analyze(
                    [task], Profile(), Preferences(), router, consent, local_index=local_index
                )
            )[0]
    return report


def main():
    global CLOUD_ENABLED
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--allow-cloud",
        action="store_true",
        help="Offer configured cloud models with per-request review",
    )
    args = parser.parse_args()
    CLOUD_ENABLED = args.allow_cloud
    if not (DIST / "index.html").is_file():
        parser.error("Build the UI first: npm --prefix web ci && npm --prefix web run build")
    app.mount("/", StaticFiles(directory=DIST, html=True))
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False)
