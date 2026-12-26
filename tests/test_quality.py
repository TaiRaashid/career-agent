import asyncio
import json
from datetime import UTC, datetime

import httpx
import pytest

from career_agent import catalog, ingest, matching, stats, storage
from career_agent import geography as geo
from career_agent.models import Job
from career_agent.profile import Profile, parse, skills
from career_agent.registry import Board
from career_agent.requirements import checks, experience
from career_agent.sources import Batch, Lever


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "tmp.sqlite3"))


def job(place="India", **kwargs):
    return Job(
        job_id="lever:zoox:1",
        location=place,
        title="Backend Developer",
        company="Test",
        source="lever",
        **kwargs,
    )


@pytest.mark.parametrize(
    "location",
    (
        "Bharuch Vadodara Surat Gandhinagar Ahmedabad Rajkot Bengaluru Bangalore "
        "Gurugram Gurgaon Hyderabad Pune Noida Baroda Ladakh Puducherry"
    ).split(),
)
def test_gazetteer(location):
    assert geo.location_status(job(location), ["India"]) == geo.CONFIRMED


def test_restrictions():
    assert geo.location_status(job(None, remote=True), ["India"]) == geo.POSSIBLE
    restricted = job("Norway", remote=True).model_copy(update={"source": "himalayas"})
    assert geo.location_status(restricted, ["India"]) == geo.OUT
    assert len(geo.REGIONS) == 36
    assert geo.location_status(job("Surat / London"), ["Gujarat"]) == geo.CONFIRMED
    assert geo.location_status(job("Gurgaon"), ["Gurugram"]) == geo.CONFIRMED
    assert geo.location_status(job("Mystery City"), ["India"]) == geo.UNKNOWN
    assert geo.location_status(job("APAC"), ["India"]) == geo.POSSIBLE
    assert (
        geo.location_status(job("Remote worldwide", timezone_offsets=[-5]), ["India"])
        == geo.OUT
    )
    assert geo.location_status(job("London"), ["India"]) == geo.OUT


@pytest.mark.parametrize("degree", ["BE", "B.E.", "BTech", "B.Tech.", "BCA", "MCA", "M.C.A."])
def test_degrees(degree):
    level = "Master's" if degree.startswith("M") else "Bachelor's"
    assert not checks(Profile(qualifications=[degree]), level + " degree required", [])[0]
    assert checks(Profile(), degree + " required", [])[0]


def test_states():
    p = parse(
        "Currently enrolled in B.Tech\nAvailable for an internship\nEducation: Class of 2027"
    )
    assert p.enrolled and p.internship_available and p.graduation_year == 2027
    assert not checks(p, "Must be enrolled. Internship availability required. Batch 2027", [])[
        0
    ]
    assert (
        checks(Profile(), "2 years experience required", [])[0]
        != checks(Profile(years=0), "2 years experience required", [])[0]
    )
    assert checks(
        Profile(), "Requirements:\nB.Tech.\nPreferred qualifications:\nJava", ["Java"]
    )[0] == ["BTech requirement not established"]
    assert experience("2 years of experience preferred") == (None, None)
    assert experience("1 to 3 years experience required") == (1, 3)
    assert experience("Fresh graduates welcome") == (0, None)
    assert not checks(p, "Docker optional. Java preferred", ["Docker", "Java"])[0]


def test_skill_separation():
    p = parse("Skills: Node.js, FastAPI, PostgreSQL, Azure, Jenkins")
    assert "JavaScript" not in p.skills and "Python" not in p.skills
    assert "Python" in p.inferred_skills
    assert "JavaScript" in skills("JS")
    assert "JavaScript" not in skills("Vue.js Next.js")


def test_passes_and_stats(monkeypatch):
    jobs = [
        job(description="Python 0-2 years experience").model_copy(
            update={"job_id": f"lever:zoox:{i}"}
        )
        for i in range(20)
    ]
    jobs.append(
        job("Surat", posted_at=datetime.now(UTC)).model_copy(
            update={"job_id": "lever:zoox:extra", "title": "SDE Intern"}
        )
    )
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(jobs, []), None)
    p = Profile(
        roles=["Software engineer"], locations=["India"], skills=["Python"], level="entry"
    )
    monkeypatch.setenv("CAREER_PASS_SIZE", "1")
    candidates = list(matching.retrieve(p))
    assert len(candidates) == len({x.job_id for x in candidates}) < 21
    assert matching.rank(p, exhaustive=True).evaluated == 21
    s = stats.report()
    assert s["years_0_2"] == 20 and s["unknown_date"] == 20
    assert s["last_7_days"] == 1 and s["internships"] == 1


@pytest.mark.parametrize("ext", ["csv", "json"])
def test_import(ext, tmp_path, monkeypatch):
    catalog.toggle("lever:zoox", False)
    rows = [dict(company="Placeholder", provider="lever", board=b) for b in ("zoox", "testco")]
    path = tmp_path / ("boards." + ext)
    path.write_text(
        json.dumps(rows)
        if ext == "json"
        else "company,provider,board\nTest,lever,zoox\nTest,lever,testco\n"
    )

    async def verify(board, automatic):
        assert board.board == "testco" and automatic
        return {"verified": True, "errors": []}

    monkeypatch.setattr(ingest, "verify", verify)
    report = asyncio.run(ingest.import_boards(path))
    assert report["skipped"] == ["lever:zoox"] and report["verified"] == ["lever:testco"]
    assert "lever:zoox" not in [b.key for b in storage.boards()]


def test_lever_pages(monkeypatch):
    monkeypatch.setenv("LEVER_PAGES", "3")

    def mock(req):
        n = int(req.url.params["skip"])
        return httpx.Response(
            200, json=[dict(id=str(x), text="SDE") for x in range(n, min(101, n + 100))]
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
            source = Lever(Board(provider="lever", board="test", company="Demo"), client)
            assert len((await source.fetch()).jobs) == 101

    asyncio.run(run())


def test_unsupported_degree_and_unknown_years():
    assert checks(Profile(qualifications=["BCA"]), "B.Tech required", [])[0]
    assert geo.location_status(job("Washington, D.C."), ["India"]) == geo.OUT
    j = job(description="2 years of experience required. SQL preferred.")
    scores = [
        matching.evaluate(Profile(roles=["backend"], years=y), j).score for y in [0, None, 2]
    ]
    assert scores[0] < scores[1] < scores[2]
