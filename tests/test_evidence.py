import pytest

from career_agent import evidence
from career_agent.evidence import Evidence, Library
from career_agent.retrieval import retrieve


@pytest.fixture
def lib():
    obj = Library()
    yield obj
    obj.db.close()


def test_sections_and_provenance(lib):
    text = """Projects
Project: Garden
Built a Python service in 2025.

- Measured 20 requests.
Project: Campus
Built mobile screens.
Experience
Employer: Example Labs (2022-2024)
Worked on data.
Education
BSc
Certifications
Linux fundamentals
Achievements
Scholarship
Skills: Python, SQL"""
    ids = lib.ingest(text, "docx")
    assert len(ids) == 7
    records = lib.records()
    assert len({e.document for e in records}) == 1
    assert records[0].section == "projects" and "20 requests" in records[0].original
    assert "Campus" not in records[0].original
    assert "2022-2024" in records[2].original
    assert all(e.source == "docx" and e.status == "unverified" for e in records)
    assert lib.ingest(text, "pdf") == []
    assert not retrieve(lib, "Python", "bm25")[0]
    assert retrieve(lib, "Python", "bm25", verified=False)[0][0].eid in ids


def test_long_project(lib):
    text = "Project: Climate data\n" + "- Built a sensor dashboard.\n" * 50
    lib.ingest(text)
    rows = list(lib.db.execute("SELECT eid,body FROM chunks"))
    assert len(rows) > 1 and len({r[0] for r in rows}) == 1
    assert all(len(body) <= 600 and body.startswith("Project: Climate") for _, body in rows)


def test_local_opt_in(tmp_path, monkeypatch, lib):
    monkeypatch.setattr(evidence, "ROOT", tmp_path / "private")
    lib.ingest("Private note")
    assert not evidence.ROOT.exists()
    saved = Library(True)
    saved.ingest("Skills: Docker\nProjects\nProject: Data lab")
    record = saved.records()[0]
    saved.put(record.model_copy(update={"original": "I used Python", "status": "verified"}))
    saved.db.close()
    saved = Library(True)
    edited = saved.records()[0]
    assert edited.id == record.id and edited.created == record.created
    assert edited.hash != record.hash and edited.normalized == "i used python"
    assert not retrieve(saved, "Docker", "bm25")[0]
    assert retrieve(saved, "Python", "bm25")[0][0].eid == record.id
    saved.remove(document=record.document)
    for table in ("evidence", "chunks", "vectors", "lex"):
        assert not saved.db.execute("SELECT * FROM " + table).fetchall()
    saved.db.close()


def test_vector_cache(lib):
    np = pytest.importorskip("numpy")

    class Fake:
        version = "one"
        inputs = []

        def encode(self, texts):
            self.inputs.extend(texts)
            return np.array([[1.0, 0.0] for t in texts], dtype="float32")

    model = Fake()
    e = Evidence(original="I built a CLI", status="verified")
    lib.put(e)

    def search():
        hits, method = retrieve(lib, "tool", "semantic", model=model)
        assert method == "semantic" and hits[0].eid == e.id

    search()
    lib.reindex()
    search()
    assert model.inputs.count(e.original) == 1
    model.version = "two"
    search()
    assert model.inputs.count(e.original) == 2
    lib.put(e.model_copy(update={"original": "I built an API"}))
    assert not lib.db.execute("SELECT * FROM vectors").fetchall()
    search()
    lib.remove(eid=e.id)
    assert not lib.db.execute("SELECT * FROM vectors").fetchall()


def test_lexical_fallback(lib, monkeypatch):
    def unavailable():
        raise FileNotFoundError

    monkeypatch.setattr("career_agent.retrieval.encoder", unavailable)
    lib.put(Evidence(original="I used Django", status="verified"))
    lib.put(Evidence(original="Possibly Django", status="inferred"))
    rows, mode = retrieve(lib, "Django")
    assert mode == "bm25" and len(rows) == 1
    lib.clear()
    assert not lib.records()
