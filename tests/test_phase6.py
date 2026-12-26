import asyncio
import json
from argparse import Namespace
from datetime import UTC, datetime

import httpx
import pytest

from career_agent import expand, matching, pages, results, stats, storage
from career_agent.feeds import Feed
from career_agent.models import Job
from career_agent.profile import Profile
from career_agent.registry import Board
from career_agent.sources import Batch, SmartRecruiters


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "db.sqlite3"))


@pytest.mark.parametrize(
    "name,row",
    [
        (
            "jobicy",
            dict(
                id=11,
                companyName="Acme",
                jobGeo="India",
                jobTitle="Dev",
                jobDescription="<b>Python</b>",
                url="https://jobicy.com/jobs/11",
                pubDate="2026-01-01T00:00:00Z",
            ),
        ),
        (
            "arbeitnow",
            dict(
                slug="sample",
                company_name="Acme",
                title="Dev",
                location="Berlin",
                description="Python",
                url="https://www.arbeitnow.com/jobs/sample",
                remote=False,
            ),
        ),
    ],
)
def test_public_feed(name, row):
    async def run():
        def reply(req):
            assert req.method == "GET" and "authorization" not in req.headers
            key = "jobs" if name == "jobicy" else "data"
            return httpx.Response(200, json={key: [row, {}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            batch = await Feed(name, client).search("software engineer", "India")
            assert len(batch.jobs) == 1 and batch.errors
            j = batch.jobs[0]
            assert j.description == "Python" and name in j.attribution.lower()
            assert str(j.source_url) == row["url"]
            assert (j.application_url == j.source_url) == (name == "jobicy")

    asyncio.run(run())


def test_smartrecruiters(monkeypatch):
    assert pages.board_link("https://jobs.smartrecruiters.com/Acme/123") == (
        "smartrecruiters",
        "Acme",
    )
    monkeypatch.setenv("SMART_WINDOW", "1")

    def reply(req):
        if req.url.path.endswith("/postings"):
            assert req.url.params["country"] == "in"
            return httpx.Response(200, json={"content": [{"id": "12"}, {"id": "13"}]})
        if req.url.path.endswith("/13"):
            return httpx.Response(403)
        return httpx.Response(
            200,
            json=dict(
                id="12",
                name="Dev",
                location=dict(fullLocation="Pune, India"),
                postingUrl="https://example.org/job",
                applyUrl="https://example.org/apply",
                jobAd={"sections": {"qualifications": {"text": "<p>SQL</p>"}}},
            ),
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            adapter = SmartRecruiters(
                Board(company="Acme", provider="smartrecruiters", board="Acme"), client
            )
            batch = await adapter.fetch()
            assert len(batch.jobs) == 1 and not batch.errors
            assert batch.jobs[0].description == "SQL"
            assert batch.jobs[0].source_url != batch.jobs[0].application_url
            assert (await adapter.fetch("13")).errors

    asyncio.run(run())


@pytest.mark.parametrize("ext", ["csv", "json"])
def test_incremental_discovery(tmp_path, monkeypatch, ext):
    path = tmp_path / ("sources." + ext)
    boards = [
        dict(company="Fixture", provider="lever", board=b)
        for b in ["zoox", "one", "ONE", "two"]
    ]
    path.write_text(
        json.dumps(boards)
        if ext == "json"
        else "company,provider,board\n"
        + "".join(f"Fixture,lever,{b['board']}\n" for b in boards)
    )
    with storage.connect() as db:
        db.execute("UPDATE sources SET enabled=0 WHERE key='lever:zoox'")
    calls = []

    async def fake(self):
        calls.append(self.config.key)
        if len(calls) == 1:
            return Batch([], ["HTTP 503"])
        return Batch([Job(job_id="job-001", company="Test", title="Dev")], [])

    monkeypatch.setattr(expand.ADAPTERS["lever"], "fetch", fake)
    args = Namespace(import_boards=path, page=None, langsearch=False, budget=1)
    assert asyncio.run(expand.run(args))["pending"] == 2
    assert asyncio.run(expand.run(args))["pending"] == 1
    assert not asyncio.run(expand.drain(10))
    with storage.connect() as db:
        assert not db.execute("SELECT enabled FROM sources WHERE key='lever:zoox'").fetchone()[
            0
        ]
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
        db.execute("UPDATE queue SET due=0 WHERE attempts=1 AND error IS NOT NULL")
    assert asyncio.run(expand.drain(1))[0]["state"] == "verified"
    assert calls == ["lever:one", "lever:two", "lever:one"]


@pytest.fixture
def profile():
    jobs = [
        Job(
            job_id=f"lever:zoox:{i:02}",
            company="A" if i < 12 else "B",
            title="Software Engineer Intern" if i < 13 else "Junior Software Engineer",
            posted_at=datetime.now(UTC) if i < 3 else None,
            location="India" if i < 14 else "London",
            description="Python 0-2 years experience",
            remote=i == 0,
            source="lever",
        )
        for i in range(15)
    ]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(jobs, []), None)
    return Profile(roles=["software engineer"], locations=["India"], skills=["Python"])


def test_cache_counts_and_filters(profile, monkeypatch):
    session = {}
    revision = storage.overview()[2]

    def load():
        return results.cached(session, profile, revision, True, 200, 0)

    first = load()
    assert first is load() and first.eligible == 14 and first.evaluated == 15
    assert len(first.matches) == 14
    assert len(list(results.select(first.matches, {}, days=7, providers=["lever"]))) == 3
    assert (
        len(list(results.select(first.matches, {}, level="Entry-level", employers=["B"]))) == 1
    )
    assert not list(results.select(first.matches, {}, score=100))
    assert len(list(results.select(first.matches, {}, remote_only=True))) == 1
    uid = first.matches[0].job.job_id
    storage.mark(uid, "saved")
    assert (
        list(results.select(first.matches, storage.markers(), view="Saved"))
        == first.matches[:1]
    )
    storage.mark(uid, "dismissed")
    assert len(list(results.select(first.matches, storage.markers()))) == 13
    assert storage.overview()[2] == revision
    profile.years = 2
    assert load() is not first
    sizes = []

    def similarity(query, docs):
        sizes.append(len(docs))
        return [1] * len(docs)

    monkeypatch.setattr(matching.semantic, "similarities", similarity)
    assert len(results.cached(session, profile, revision, True, 200, 4).matches) == 14
    assert sizes == [4]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch([], []), None)
    revision = storage.overview()[2]
    assert not load().matches


@pytest.mark.parametrize("cap,expected", [(0, 14), (1, 2), (2, 4), (5, 7)])
def test_global_diversity_and_pagination(profile, cap, expected):
    matches = results.cached({}, profile, 0, True, 200, 0).matches
    main, groups = results.diversify(matches, cap)
    assert len(main) == expected and len(groups) == 2
    assert len(groups["a"]) == 12
    assert results.page(main, 10, 1) + results.page(main, 10, 2) == main
    assert main == sorted(main, key=lambda m: (-m.score, m.job.job_id))
    assert results.cached({}, profile, 0, True, 200, 0).matches == matches


def test_intersections(profile):
    c = stats.report()["intersections"]
    assert c["india_internships"] == dict(jobs=12, employers=2)
    assert c["india_remote_internships"] == dict(jobs=1, employers=1)
    assert c["india_entry"]["jobs"] == 1 and c["india_0_2"]["jobs"] == 13
    assert c["relevant_last_7_days"] == dict(jobs=3, employers=1)


def test_programming_rss():
    from career_agent.feeds import programming_feed

    rss = b"""<rss><channel><item><title>Example: Backend Engineer</title>
    <link>https://weworkremotely.com/remote-jobs/example</link><region>Worldwide</region>
    <description><![CDATA[<p>Python</p>]]></description>
    <pubDate>Sat, 28 Nov 2026 06:00:59 +0000</pubDate></item>
    <item><title>Malformed</title></item></channel></rss>"""

    async def run():
        def reply(req):
            assert req.url.host == "weworkremotely.com"
            return httpx.Response(200, content=rss)

        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            batch = await programming_feed(client)
            assert len(batch.jobs) == 1 and batch.errors
            j = batch.jobs[0]
            assert j.remote and j.company == "Example" and j.description == "Python"
            assert "We Work Remotely" in j.attribution and j.posted_at.year == 2026

    asyncio.run(run())


def test_review_only_and_provenance(monkeypatch):
    monkeypatch.delenv("CAREER_ALLOWED_URLS", raising=False)
    args = Namespace(
        import_boards=None, page="https://example.org/careers", langsearch=False, budget=0
    )
    assert asyncio.run(expand.run(args))["errors"]
    expand.links(
        "langsearch",
        [
            "https://jobs.smartrecruiters.com/Example/123?key=x",
            "https://example.org/jobs",
            "https://127.0.0.1/",
        ],
    )
    with storage.connect() as db:
        rows = [dict(row) for row in db.execute("select * from discoveries")]
        assert len(rows) == 2 and "key=x" not in str(rows)
        assert rows[0]["source"] == "smartrecruiters:Example"
        assert rows[1]["state"] == "pending review"


def test_ui_expand_save_dismiss(profile):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.text_area[0].set_value("Skills: Python")
    app.button[0].click().run()
    assert not app.exception and len(app.metric) == 2
    app.checkbox(key="morea").check().run()
    assert not app.exception and len(app.metric) > 2
    first = next(b for b in app.button if b.label == "Save")
    uid = first.key[4:]
    first.click().run()
    assert storage.markers()[uid] == "saved"
    app.button(key="dismiss" + uid).click().run()
    assert storage.markers()[uid] == "dismissed" and not app.exception
