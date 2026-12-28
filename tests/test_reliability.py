import asyncio

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("langchain_ollama")
from career_agent import storage
from career_agent.agent import Settings, run
from career_agent.agent_eval import Script, local
from career_agent.comparison import TEXT, score
from career_agent.intent import SearchIntent
from career_agent.local_model import Action, Planner
from career_agent.scenarios import DEV, jobs
from career_agent.sources import Batch


@pytest.fixture
def records(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "fixture.db"))
    data = jobs()
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(data, []), None)
    return data


def test_logic():
    i = SearchIntent.parse("Java OR Python and PostgreSQL, Redis preferred, without Docker")
    assert i.alternatives == [["Java", "Python"]] and i.required == ["PostgreSQL"]
    assert i.preferred == ["Redis"] and i.excluded == ["Docker"]
    assert SearchIntent.parse("Spring Boot jobs").required == ["Spring Boot"]
    assert SearchIntent.parse("Remote preferred").remote == "preferred"
    assert SearchIntent.parse("Jobs").remote == "any"
    with pytest.raises(ValueError):
        SearchIntent.parse("Java without Java")
    assert SearchIntent.parse("Backend internships in Bangalore or Pune").locations == [
        "bengaluru",
        "pune",
    ]


def test_pagination(records):
    pages = [storage.planned(["Python", "Java"], 3, n) for n in (0, 3, 6)]
    assert [p.next_offset for p in pages] == [3, 6, 9]
    ids = [j.job_id for p in pages for j in p.jobs]
    assert ids == [j.job_id for j in storage.planned(["Python", "Java"], 9, 0).jobs]
    assert len(set(ids)) == 9
    assert not storage.planned(['" OR void'], 4, 0).jobs


def execute(goal, planner, **opts):
    return asyncio.run(
        run(
            goal,
            text=TEXT,
            planner=planner,
            connect=local,
            config=Settings(history=":memory:", **opts),
        )
    )


@pytest.mark.parametrize("index", [0, 1, 2, 3, 6, 8, 9, 11, 12, 14, 16, 19, 27])
def test_hard_requirements(records, index):
    goal, terms, expected, _ = DEV[index]
    for planner in (Script(terms.split("|")[0]), Script("offline")):
        s = execute(goal, planner)
        ids = {int(m.job.job_id.split(":")[-1]) for m in s.final}
        assert ids == set(expected), (s.errors, s.passes)
        assert s.tools >= 0 and s.models >= 0
        assert not set(s.excluded) & s.shortlist.keys()


def test_agent_budget(records):
    s = execute("Python", Script("Python"), page_size=2, candidates=4)
    assert len(s.retrieved) <= 4
    assert [p.get("offset") for p in s.passes] == [0, 2]
    assert len(s.final) == len({m.job.job_id for m in s.final})
    assert len({m.job.company for m in s.final}) == len(s.final)
    assert len(s.shortlist) + len(s.excluded) == len(s.retrieved)


def test_clarification_and_filters(records):
    s = execute("Python in Pune without Mumbai", Script("offline"))
    assert s.final and {m.job.location for m in s.final} == {"Pune"}
    conflict = execute("Python without Python", Script("offline"))
    assert conflict.reasons == ["intent interpretation failure"] and not conflict.final
    i = SearchIntent.parse("Java OR Python OR Kotlin and PostgreSQL OR Redis")
    assert i.alternatives == [["Java", "Python", "Kotlin"], ["PostgreSQL", "Redis"]]
    assert SearchIntent.parse("Python preferred and Java mandatory").required == ["Java"]


def test_timeout_and_budgets(records):
    class Timeout(Script):
        async def choose(self, *args):
            raise TimeoutError

    s = execute("Node.js and TypeScript", Timeout("Node.js"))
    assert s.fallback and "model timeout" in s.reasons and s.final
    limited = execute("Rust", Script("Rust"), models=0)
    assert limited.fallback and "exhausted execution budget" in limited.reasons
    assert limited.final and limited.calls == 0


def test_hybrid(records):
    methods = []

    class Retry(Planner):
        async def healthy(self):
            return True

        async def choose(self, goal, previous, count, native=None):
            methods.append(native)
            if not native:
                raise ValueError
            return Action(tool="search_jobs", query="Python"), 25

    s = execute("Python", Retry(Settings()), method="hybrid", models=2)
    assert methods == [False, True] and s.calls == 2
    assert s.final and not s.fallback
    assert "invalid structured action" in s.reasons


def test_metrics():
    result = score([2, 1], [1, 2], [1])
    assert result["precision"] == 0.2 and result["recall"] == 1
    assert 0 < result["ndcg"] < 1
    assert score([], [], [])["ndcg"] is None
