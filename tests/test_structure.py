import asyncio

import pytest
from fastmcp import Client

from career_agent import fit, storage, structure
from career_agent.models import Job
from career_agent.server import mcp
from career_agent.sources import Batch


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "structure.db"))


def save(text):
    job = Job(
        job_id="lever:zoox:1",
        source="lever",
        company="Fixture",
        location="India",
        title="Backend Intern",
        description=text,
    )
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch([job], []), None)
        return tuple(
            db.execute("SELECT digest,version,processed FROM job_structure").fetchone()
        )


def test_cache(monkeypatch):
    first = save("Required skills: Python")
    assert save("Required skills: Python") == first
    assert save("Required skills: Docker")[0] != first[0]
    assert storage.backfill() == 0
    monkeypatch.setattr(structure, "VERSION", 99)
    assert storage.backfill() == 1
    assert storage.backfill() == 0
    with storage.connect() as db:
        db.execute("DELETE FROM jobs")
        assert db.execute("SELECT count(*) FROM job_structure").fetchone()[0] == 0


def test_existing_index():
    save("Python required")
    with storage.connect() as db:
        db.executescript(
            "DROP TRIGGER remove_structure;DROP TABLE job_structure;PRAGMA user_version=7;"
        )
    assert storage.backfill() == 1
    assert storage.overview()[0] == 1


def test_mcp_structured():
    save("Requirements\nPython")

    async def run():
        async with Client(mcp) as client:
            result = await client.call_tool(
                "match_jobs",
                dict(
                    profile=dict(skills=["Python"], projects=["Built a Python API."]),
                    structured=True,
                ),
            )
            assert result.structured_content["ranking"] == "Structured"
            assert result.structured_content["matches"][0]["job"]["company"] == "Fixture"

    asyncio.run(run())


def test_mixed_logic_and_duration():
    text = "Qualifications\n2-4 years with Python\nReact or Node.js and Docker"
    doc = structure.job_sections(text)
    assert doc.passages[0].years == (2, 4)
    assert doc.passages[0].priority == "mandatory"
    assert fit.structured_lines(doc) == fit.lines(text)
    assert fit.lines(text)[1].operator == "review"


def test_optional_similarity_preserves_job_identity(monkeypatch):
    from career_agent import shortlisting

    np = pytest.importorskip("numpy")

    class Encoder:
        def encode(self, texts):
            return np.array([[1, 0] if "React" in text else [0, 1] for text in texts])

    monkeypatch.setattr(shortlisting.retrieval, "encoder", Encoder)
    rows = {key: {"links": [{"line": 1, "requirement": key}]} for key in ("Java", "React")}
    index = shortlisting.evidence("Projects\nBuilt a React dashboard.")
    assert shortlisting.semantic_scores(rows, index) == {"Java": 0, "React": 1}
