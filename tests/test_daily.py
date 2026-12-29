import asyncio
import csv
import time
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from career_agent import daily, ingestion, storage
from career_agent.matching import evaluate
from career_agent.models import Job
from career_agent.personal import Journal, Preferences
from career_agent.personal_eval import benchmark
from career_agent.profile import Profile
from career_agent.recommend import Memory, rank
from career_agent.sources import Batch

KEY = "lever:zoox"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "public.db"))


@pytest.fixture
def job():
    return Job(
        job_id=KEY + ":a",
        source="lever",
        company="Sample",
        title="Backend Intern",
        location="India",
        description="Python SQL private-body",
        application_url="https://example.org/job/1",
    )


def save(jobs, errors=(), source=KEY):
    with storage.connect() as db:
        storage.save(db, source, Batch(jobs, list(errors)), 1)


def test_migration(job):
    save([job])
    storage.mark(job.job_id, "saved")
    with storage.connect() as db:
        db.executescript("DROP TABLE observations; DROP TABLE changes; PRAGMA user_version=6;")
        db.execute("UPDATE sources SET enabled=0 WHERE key='ashby:linear'")
    assert not daily.recent("")
    save([job])
    assert not daily.recent("")
    assert storage.markers() == {job.job_id: "saved"}
    assert all(b.key != "ashby:linear" for b in storage.boards())
    assert storage.detail(job.job_id) == job


def test_incremental_and_interruption(job, monkeypatch):
    stamp = storage.now()
    monkeypatch.setattr(storage, "now", lambda: stamp)
    save([job, job])
    first = daily.recent("", True)
    assert job.job_id in first
    save([job.model_copy(update={"retrieved_at": datetime.now(UTC)})])
    with pytest.raises(RuntimeError), storage.connect() as db:
        storage.save(db, KEY, Batch([], []), 1)
        raise RuntimeError
    assert daily.recent("") == first
    save([], ["pagination exhausted"])
    assert storage.detail(job.job_id)
    save([job.model_copy(update={"description": "Kotlin"})])
    assert storage.search("kotlin").jobs and not storage.search("Python").jobs
    save([])
    assert not storage.detail(job.job_id)
    with storage.connect() as db:
        assert tuple(
            db.execute(
                "SELECT sum(added),sum(updated),sum(unchanged),sum(expired) FROM changes"
            ).fetchone()
        ) == (1, 1, 1, 1)
        assert db.execute("SELECT retired FROM observations").fetchone()[0]


@pytest.mark.parametrize("source", ["remotive", "smartrecruiters:BoschGroup", "career:x"])
def test_window_never_retires_omissions(job, source):
    save([job], source=source)
    save([], source=source)
    with storage.connect() as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1
    save(
        [job.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(days=1)})],
        source=source,
    )
    with storage.connect() as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


def test_retry_after_and_due(monkeypatch):
    seen = []

    async def respond(request):
        seen.append(request)
        return httpx.Response(429, headers={"Retry-After": "7200"})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        ingestion.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(respond), **kw),
    )
    assert KEY in daily.due(24)
    result = asyncio.run(ingestion.refresh([KEY, KEY]))
    assert len(seen) == 1 and result["errors"] and KEY not in daily.due(24)
    assert daily.history()[0]["partial"] == 1
    with storage.connect() as db:
        assert db.execute("SELECT next_request FROM sources WHERE key=?", (KEY,)).fetchone()[
            0
        ] > (time.time() + 7100)


def test_private_corrections_and_deletion(tmp_path, job):
    path = tmp_path / "journal.db"
    j = Journal(path)
    p = Preferences(preferred=["Python"], availability=date.today(), compensation="Private")
    j.save(p)
    j.record(job, action="Saved", skills=["Python"])
    j.record(job, action="Dismissed")
    assert not Memory.read(j).signals
    j.undo(j.events()[0]["seq"])
    j.db.close()
    j = Journal(path)
    assert j.preferences() == p and Memory.read(j).signals
    assert "Private" not in repr(Memory.read(j))
    assert "private-body" not in str(j.events())
    j.forget_feedback()
    assert not j.events() and j.preferences() == p
    j.erase()
    assert j.preferences() == Preferences()
    j.db.close()


def test_applied_requires_confirmation_and_survives_expiry(job):
    j = Journal()
    save([job])
    for args in (
        dict(stage="Applied"),
        dict(action="Applied"),
        dict(stage="Applied", keep_applied=True),
    ):
        with pytest.raises(ValueError):
            j.record(job, **args)
    j.record(job, stage="Applied", confirmed=True)
    j.record(job, stage="Applied", keep_applied=True, notes="update")
    j.record(
        job, stage="Interview", deadline=date.today(), followup=date.today(), notes=" \t=cmd()"
    )
    other = job.model_copy(update={"job_id": "job-222"})
    with pytest.raises(ValueError):
        j.record(other, stage="Applied", confirmed=True)
    save([])
    assert not storage.detail(job.job_id)
    row = list(csv.reader(j.export().splitlines()))[1]
    assert row[7].startswith("'") and row[3] == str(job.application_url)
    j.forget_feedback()
    assert len(j.events()) == 3 and job.job_id in Memory.read(j).blocked
    j.undo(j.events()[0]["seq"])
    assert j.current()[job.job_id]["stage"] == "Applied"


def test_hard_filters_and_feedback(job):
    profile = Profile(skills=["Python"], locations=["India"])
    m = evaluate(profile, job)
    j = Journal()
    j.save(Preferences(preferred=["Python"], required=["SQL"]))
    assert rank([m, m], Memory.read(j))[0].score == m.score + 4
    j.record(
        job.model_copy(update={"job_id": "job-332", "application_url": None}),
        action="Wrong role",
    )
    assert rank([m], Memory.read(j))[0].score == m.score + 3
    for p in (
        Preferences(excluded=["SQL"]),
        Preferences(remote="require"),
        Preferences(freshness_days=2, require_fresh=True),
        Preferences(excluded_locations=["India"]),
        Preferences(required=["Java"]),
    ):
        j.save(p)
        for mode in ("baseline", "explicit", "learned"):
            assert not rank([m], Memory.read(j, mode))


def test_eval():
    data = benchmark()
    for r in data.values():
        assert not r["duplicate"] and not r["violations"] and r["eligible"] == 20
    hist = data["learned"]["ndcg_by_history"]
    assert hist["cold"] == hist["conflict"] == data["explicit"]["ndcg"]


def test_local_agent_boundary(job):
    pytest.importorskip("langgraph")
    from career_agent.agent import Settings, run
    from career_agent.agent_eval import local
    from career_agent.agent_tools import ALLOWED

    class Offline:
        async def healthy(self):
            return False

    save([job])
    j = Journal()

    def search():
        return asyncio.run(
            run(
                "backend internships",
                profile=Profile(skills=["Python"]),
                connect=local,
                planner=Offline(),
                config=Settings(history=":memory:"),
                memory=Memory.read(j),
            )
        )

    result = search()
    assert result.fallback and result.final
    j.record(job, stage="Applied", confirmed=True, notes="Secret")
    result = search()
    assert not result.final and "Secret" not in repr(result.history)
    assert {e["tool"] for e in result.history if e["tool"]} <= ALLOWED


def test_dashboard_and_tracker(job):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    save([job])
    app = AppTest.from_file("../app.py", default_timeout=25).run()
    app.radio(key="navigation").set_value("Preferences").run()
    assert not app.exception
    app.session_state["journal"].save(Preferences(roles=["Backend"]))
    app.radio(key="navigation").set_value("Daily dashboard").run()
    assert not app.exception
    app.button(key="track" + job.job_id).click().run()
    app.radio(key="navigation").set_value("Applications").run()
    assert not app.exception and app.session_state["journal"].current()
    assert not app.session_state["disk9"]
    next(x for x in app.selectbox if x.label == "Status").set_value("Applied")
    next(x for x in app.button if x.label == "Update tracker").click().run()
    assert (
        app.error
        and app.session_state["journal"].current()[job.job_id]["stage"] == "Discovered"
    )
    app.checkbox[0].check()
    next(x for x in app.button if x.label == "Update tracker").click().run()
    assert (
        not app.exception
        and app.session_state["journal"].current()[job.job_id]["stage"] == "Applied"
    )


def test_requirements_and_partial_detail(job):
    for opts in (
        dict(require_location=True),
        dict(require_fresh=True),
        dict(required=["SQL"], excluded=["sql"]),
    ):
        with pytest.raises(ValueError):
            Preferences(**opts)
    save([job])
    with storage.connect() as db:
        storage.save(db, KEY, Batch([], [], complete=False), 2)
    assert storage.detail(job.job_id)


def test_private_selective_scope(job):
    m = evaluate(Profile(skills=["Python"], locations=["India"]), job)
    journal = Journal()
    journal.record(job, action="Saved")
    assert not rank([m], Memory.read(journal, allowed=set()))
    assert rank([m], Memory.read(journal, allowed={job.job_id}))
    journal.save(Preferences(remote="exclude"))
    assert not rank([m], Memory.read(journal))
