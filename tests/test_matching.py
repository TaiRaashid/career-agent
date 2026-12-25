import asyncio
from io import BytesIO

import pytest
from docx import Document
from fastmcp import Client
from fastmcp.exceptions import ToolError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from career_agent import matching, semantic, storage
from career_agent.models import Job
from career_agent.profile import Profile, parse, read_upload
from career_agent.server import mcp
from career_agent.sources import Batch

TEXT = """Skills: Python, SQL, FastAPI, JavaScript
Projects:
Built dashboards
Experience:
Intern, local tooling
Education: B.Tech, expected graduation 2027
Target roles: backend engineer
Preferred locations: India
"""


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "local.sqlite3"))
    rows = [
        Job(
            job_id=f"lever:zoox:{n}",
            company="Fixture",
            title=title,
            location=location,
            source="lever",
            description=body,
            application_url=f"https://example.org/jobs/{n}",
        )
        for n, (title, location, body) in enumerate(
            [
                ("Junior Backend Engineer", "Bangalore", "Python SQL FastAPI"),
                ("Backend Engineer", "Remote, United States", "Python FastAPI"),
                (
                    "Backend Engineer",
                    "Remote",
                    "Python required. PhD required. 4+ years of experience.",
                ),
                ("Senior Backend Engineer", "India", "SQL"),
                ("Backend Intern", "Worldwide", "Java required. Graduating in 2026."),
            ]
        )
    ]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(rows, []), None)
    return rows


def test_parse_supported_facts():
    profile = parse(TEXT)
    assert profile.skills == ["Python", "JavaScript", "SQL", "FastAPI"]
    assert profile.projects == ["Built dashboards"]
    assert profile.roles == ["backend engineer"]
    assert profile.locations == ["India"]
    assert profile.graduation_year == 2027
    assert profile.years is None
    assert not profile.recommendations


def test_no_invented_evidence():
    p = parse("No Java experience\nProjects: Python API using FastAPI\nDesired skills: AWS")
    assert "Java" not in p.skills and "AWS" not in p.skills
    assert p.roles == [] and p.recommendations
    assert not p.qualifications and p.years is None
    with pytest.raises(ValueError):
        parse(" ")


def test_docx():
    document = Document()
    document.add_paragraph("Skills: SQL, Python")
    buf = BytesIO()
    document.save(buf)
    assert "Python" in parse(read_upload("cv.docx", buf.getvalue())).skills


def test_pdf():
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 10 Tf 10 20 Td (Skills: Python) Tj ET")
    page[NameObject("/Contents")] = stream
    buf = BytesIO()
    writer.write(buf)
    assert "Python" in read_upload("cv.pdf", buf.getvalue())


@pytest.mark.parametrize(
    "name,data",
    [("cv.docx", b"bad"), ("x.html", b"bad"), ("x.pdf", b"bad"), ("x.pdf", b"x" * 5000001)],
)
def test_bad_files(name, data):
    with pytest.raises(ValueError):
        read_upload(name, data)


def test_gaps_and_geography(jobs):
    profile = parse(TEXT, level="entry")
    results = matching.rank(profile)
    assert results == matching.rank(profile)
    assert len(results.matches) == 3
    assert results.matches[0].job == jobs[0]
    assert results.matches[0].score == 100
    other = {m.job.title: m for m in results.matches}
    assert other["Backend Engineer"].location_status == "unconfirmed"
    assert len(other["Backend Engineer"].missing_requirements) == 2
    assert len(other["Backend Intern"].missing_requirements) == 2
    assert matching.rank(parse(TEXT, level="intern")).matches[0].job == jobs[4]


def test_unconfirmed_degree(jobs):
    p = Profile(qualifications=["No PhD"], skills=["Python"])
    assert any("Doctorate" in gap for gap in matching.evaluate(p, jobs[2]).missing_requirements)


def test_semantic_fallback(jobs, monkeypatch):
    def fail(*args):
        raise ImportError

    monkeypatch.setattr(semantic, "similarities", fail)
    p = parse(TEXT)
    fallback = matching.rank(p, use_semantic=True)
    assert "unavailable" in fallback.ranking and fallback.matches == matching.rank(p).matches


def test_mcp_local_only(jobs, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    async def run():
        async with Client(mcp) as client:
            for filename in ["../secret.docx", "C:/secrets/x.pdf", "invalid.txt"]:
                with pytest.raises(ToolError):
                    await client.call_tool("process_resume", {"filename": filename})
            profile = await client.call_tool("process_resume", {"text": TEXT, "level": "entry"})
            results = await client.call_tool(
                "match_jobs", {"profile": profile.structured_content}
            )
            assert results.data.matches[0].job.job_id == jobs[0].job_id
            assert "description" not in results.structured_content["matches"][0]["job"]

    asyncio.run(run())


def test_backend_and_cohort_requirements(jobs):
    profile = parse(TEXT, level="entry")
    job = jobs[0].model_copy(update={"title": "Frontend Engineer"})
    assert matching.evaluate(profile, job) is None
    job = jobs[0].model_copy(
        update={"description": "2026 and 2027 graduate. Hands-on experience with AI is a must."}
    )
    match = matching.evaluate(profile, job)
    assert match.missing_requirements == ["AI required but not evidenced"]
    assert parse("Skills: Python, no AWS").skills == ["Python"]


def test_local_topics_if_installed():
    pytest.importorskip("numpy")
    data = [
        "python django database server",
        "python database sql",
        "python sql django",
        "sales budget accounts",
        "budget sales accounting",
        "accounting sales accounts",
    ]
    scores = semantic.similarities("python django", data)
    assert scores[0] > scores[-1]


def test_uploaded_file_over_mcp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "uploads"
    folder.mkdir()
    document = Document()
    document.add_paragraph("Skills: SQL, Python")
    document.save(folder / "cv.docx")

    async def read():
        async with Client(mcp) as client:
            return await client.call_tool("process_resume", {"filename": "cv.docx"})

    assert asyncio.run(read()).structured_content["skills"] == ["Python", "SQL"]


def test_streamlit_if_installed(jobs):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.text_area[0].set_value(TEXT)
    app.button[0].click().run()
    assert not app.exception and app.metric
    assert app.metric[0].value.endswith("/100")


def test_no_exaggerated_experience_or_unsupported_countries(jobs):
    profile = parse(
        "I do not have 4 years of experience.\nSkills: Python, SQL", locations=["India"]
    )
    assert profile.years is None
    job = jobs[0].model_copy(
        update={
            "location": "Remote, Global",
            "description": "Must be based in the United States.",
        }
    )
    assert matching.evaluate(profile, job) is None
