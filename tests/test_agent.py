import asyncio
import sqlite3
from contextlib import asynccontextmanager

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langchain_ollama")

from jsonschema import ValidationError

from career_agent.agent import Settings, run
from career_agent.agent_eval import Script, evaluate, local, metrics
from career_agent.agent_tools import session
from career_agent.profile import Profile


def test_evaluation():
    rows = asyncio.run(evaluate())
    for row in rows:
        assert row["complete"] and row["correct"], row
    scores = metrics(rows)
    assert scores["unsupported_claims"] == scores["invalid_tool_rate"] == 0
    assert scores["fallback"] == 0.2
    assert scores["valid_output"] == 16 / 17


def test_boundary():
    async def check():
        async with local() as g:
            for name, args in [
                ("search_jobs", {"mode": "live"}),
                ("search_jobs", {"mode": "indexed", "limit": 101}),
                ("get_job_details", {"mode": "indexed", "job_id": "lever:zoox:1"}),
                ("process_resume", {"filename": "secret.pdf"}),
                ("process_resume", {"text": "other"}),
                ("match_jobs", {"profile": {}, "job_ids": ["lever:zoox:1"]}),
                ("refresh_job_index", {}),
                ("discover_job_sources", {"action": "web"}),
            ]:
                with pytest.raises((ValueError, ValidationError)):
                    g.validate(name, args, set(), "authorized")

    asyncio.run(check())


def test_endpoint():
    with pytest.raises(ValueError):
        Settings(endpoint="https://example.org")


def test_stdio_privacy_and_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "empty.db"))
    path = str(tmp_path / "trace.db")
    s = asyncio.run(
        run(
            "private goal",
            text="Skills: Python, SQL\nPrivate evidence",
            config=Settings(history=path, tools=2),
            planner=Script("offline"),
            connect=session,
        )
    )
    assert s.tools == s.calls == 0
    assert "Index empty" in s.errors[0]
    with sqlite3.connect(path) as db:
        events = str(db.execute("SELECT * FROM events").fetchall())
    db.close()
    assert "private" not in events.lower() and "Python" not in events
    assert "process_resume" in events and "get_source_status" in events


def test_interruption():
    @asynccontextmanager
    async def blocked():
        await asyncio.sleep(10)
        yield

    s = asyncio.run(
        run(
            "private",
            profile=Profile(skills=["Python"]),
            connect=blocked,
            planner=Script("offline"),
            config=Settings(seconds=0.02, history=":memory:"),
        )
    )
    assert s.history[-1]["node"] == "interrupted" and not s.final


def test_conflict():
    s = asyncio.run(
        run(
            "internships",
            profile=Profile(skills=["Java"], level="entry"),
            connect=local,
            planner=Script("offline"),
            config=Settings(history=":memory:"),
        )
    )
    assert not s.final and s.calls == 0 and "conflicts" in s.errors[0]


def test_empty_page_rescue(tmp_path, monkeypatch):
    from career_agent import storage
    from career_agent.models import Job
    from career_agent.sources import Batch

    monkeypatch.setenv("CAREER_DB", str(tmp_path / "rescue.db"))
    job = Job(
        job_id="lever:zoox:2",
        source="lever",
        title="Backend Intern",
        company="Test",
        location="India",
        description="Python",
    )
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch([job], []), None)
    s = asyncio.run(
        run(
            "backend internships",
            profile=Profile(skills=["Python"]),
            connect=local,
            planner=Script("nothing"),
            config=Settings(refinements=0, models=1, tools=3, history=":memory:"),
        )
    )
    assert s.fallback and s.final[0].job.job_id == job.job_id
    assert s.models == s.tools == 0


def test_repeat_and_deadline(tmp_path, monkeypatch):
    from career_agent import storage
    from career_agent.agent import Action
    from career_agent.models import Job
    from career_agent.sources import Batch

    class Repeat(Script):
        async def choose(self, *args):
            return Action(tool="search_jobs", query="nothing"), None

    monkeypatch.setenv("CAREER_DB", str(tmp_path / "repeat.db"))
    with storage.connect() as db:
        storage.save(
            db,
            "lever:zoox",
            Batch(
                [
                    Job(
                        job_id="lever:zoox:3",
                        source="lever",
                        title="Developer",
                        company="Test",
                        location="Remote",
                    )
                ],
                [],
            ),
            None,
        )
    s = asyncio.run(
        run(
            "developer",
            profile=Profile(skills=["Python"]),
            connect=local,
            planner=Repeat("nothing"),
            config=Settings(history=":memory:"),
        )
    )
    assert s.fallback and s.calls == 2 and not s.final
    assert (
        sum(e["tool"] == "search_jobs" and e["node"] == "execute_mcp_tool" for e in s.history)
        == 1
    )


def test_ui_agent(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from career_agent.local_model import Planner

    monkeypatch.setenv("CAREER_DB", str(tmp_path / "ui.db"))
    monkeypatch.setattr(Planner, "healthy", Script("offline").healthy)
    app = AppTest.from_file("../app.py", default_timeout=60).run()
    app.sidebar.radio[0].set_value("Agent Mode").run()
    assert not app.exception
    assert app.button[0].label == "Start agent"
