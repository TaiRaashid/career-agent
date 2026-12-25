import asyncio

import httpx
import pytest

from career_agent import catalog, feeds, ingestion, storage


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "jobs.sqlite3"))
    monkeypatch.setenv("HIMALAYAS_PAGES", "4")
    monkeypatch.setenv("HIMALAYAS_JOBS", "20")
    monkeypatch.setenv("HIMALAYAS_MODE", "search")
    monkeypatch.delenv("LANGSEARCH_API_KEY", raising=False)


def job(n, **kw):
    return {
        "companyName": "Acorn",
        "title": "Developer",
        "expiryDate": 4102444800,
        "pubDate": 1700000000,
        "guid": f"https://himalayas.app/jobs/{n}",
        "applicationLink": f"https://example.org/{n}",
        **kw,
    }


def fetch(handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await feeds.himalayas(client, "intern", "India")

    return asyncio.run(run())


def test_search_short_pages_duplicates_expiry():
    calls = []

    def handler(req):
        calls.append(req)
        assert req.url.params["country"] == "IN" and req.url.params["q"] == "intern"
        page = int(req.url.params["page"])
        rows = {1: [job(1)], 2: [job(1), job(2), job(3, expiryDate=100)]}
        return httpx.Response(200, json={"jobs": rows.get(page, []), "totalCount": 1})

    batch = fetch(handler)
    assert len(calls) == 3 and len(batch.jobs) == 2
    assert batch.jobs[0].updated_at.year == 2023 and batch.jobs[0].posted_at is None
    assert batch.jobs[0].eligible_country == "India"


def test_browse_country_and_cursor(monkeypatch):
    monkeypatch.setenv("HIMALAYAS_MODE", "browse")
    calls = []

    def handler(req):
        calls.append(req)
        assert req.url.path == "/jobs/api"
        if len(calls) == 1:
            return httpx.Response(
                200,
                json={
                    "nextCursor": "abc",
                    "jobs": [
                        job(1, locationRestrictions=["Canada"]),
                        job(2, timezoneRestrictions=[1]),
                    ],
                },
            )
        assert req.url.params["cursor"] == "abc"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    job(3, locationRestrictions=["India"], timezoneRestrictions=[5.5]),
                    job(4),
                ],
                "nextCursor": "abc",
            },
        )

    batch = fetch(handler)
    assert len(calls) == 2 and len(batch.jobs) == 2 and batch.errors


def test_budget_and_partial_errors(monkeypatch):
    def handler(req):
        if req.url.params["page"] == "2":
            return httpx.Response(403)
        return httpx.Response(200, json={"jobs": [job(1), job(2)]})

    batch = fetch(handler)
    assert len(batch.jobs) == 2 and "403" in batch.errors[0]
    monkeypatch.setenv("HIMALAYAS_JOBS", "1")
    assert len(fetch(handler).jobs) == 1
    monkeypatch.setenv("HIMALAYAS_PAGES", "1")
    assert not fetch(handler).errors


def test_langsearch_allowlist_provenance_and_privacy(monkeypatch):
    monkeypatch.setenv("LANGSEARCH_API_KEY", "placeholder")

    async def request(client, url, **kw):
        assert url == "https://api.langsearch.com/v1/web-search"
        assert kw["json"] == {"query": "intern India careers jobs", "count": 10}
        assert kw["method"] == "POST"
        return {
            "code": 200,
            "data": {
                "webPages": {
                    "value": [
                        {"url": s}
                        for s in [
                            "https://jobs.lever.co/testco/42?token=x",
                            "https://example.org/careers",
                            "http://localhost",
                            "https://127.0.0.1/private",
                            "https://user@example.org/",
                        ]
                    ]
                }
            },
        }

    async def verify(board, automatic):
        assert automatic and board.board == "testco"
        with storage.connect() as db:
            storage.register(db, board)
        return {"verified": True}

    monkeypatch.setattr(catalog, "request", request)
    monkeypatch.setattr(catalog, "verify", verify)
    engine = catalog.LangSearch()
    for role, region in [("private@example.com", "India"), ("intern", "resume content")]:
        with pytest.raises(ValueError):
            asyncio.run(engine.links(role, region))
    result = asyncio.run(engine.links("intern", "India"))
    assert len(result["discoveries"]) == 2
    assert result["discoveries"][0]["state"] == "verified"
    assert result["discoveries"][1]["state"] == "pending review"
    saved = ingestion.status()["discoveries"]
    assert len(saved) == 2 and "token=" not in str(saved)
    assert all(item["origin"] == "langsearch" for item in saved)
    catalog.toggle("lever:testco", False)
    assert asyncio.run(engine.links("intern", "India"))["discoveries"][0]["state"] == "disabled"


def test_disabled_by_default():
    with pytest.raises(ValueError, match="not configured"):
        asyncio.run(catalog.LangSearch().links("intern", "India"))


def test_migration_preserves_disabled():
    catalog.toggle("lever:zoox", False)
    with storage.connect() as db:
        db.execute("DELETE FROM sources WHERE key='lever:hevodata'")
        db.execute("PRAGMA user_version=2")
    keys = [b.key for b in storage.boards()]
    assert "lever:hevodata" in keys and "lever:zoox" not in keys
