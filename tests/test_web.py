import asyncio
from io import BytesIO

import httpx
import pytest
from docx import Document

from career_agent import storage
from career_agent.llm.base import GROQ, LOCAL, Result
from career_agent.models import Job
from career_agent.sources import Batch

pytest.importorskip("fastapi")
from career_agent import web  # noqa: E402

DATA = dict(description="Python required. AWS preferred.", experience="Built a Python API.")
URL = "http://127.0.0.1:8000"


@pytest.fixture
def send(monkeypatch, tmp_path):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "db.sqlite3"))
    monkeypatch.setattr(web, "ROOT", tmp_path)
    monkeypatch.setattr(web, "pending", {})
    monkeypatch.setattr(web, "CLOUD_ENABLED", False)

    def post(path="check", data=None, headers=None, method="POST", **kwargs):
        async def request():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=web.app), base_url=URL
            ) as c:
                return await c.request(
                    method,
                    "/api/" + path,
                    headers={"origin": URL, "x-careeragent": "1", **(headers or {})},
                    json=data,
                    **kwargs,
                )

        return asyncio.run(request())

    return post


def test_check(send):
    res = send(data=DATA)
    assert res.headers["cache-control"] == "no-store"
    assert [f["relation"] for f in res.json()["findings"]] == ["direct", "missing"]
    assert res.json()["calls"] == []
    invalid = send(data=dict(experience="private-resume"))
    assert invalid.status_code == 422 and "private-resume" not in invalid.text
    for key in ("origin", "host", "x-careeragent"):
        assert send(data=DATA, headers={key: "external.example"}).status_code == 403


def test_document(send):
    buf = BytesIO()
    doc = Document()
    doc.add_paragraph("Built an API.")
    doc.save(buf)
    headers = {"x-document": "file.docx"}
    assert send("document", headers=headers, content=buf.getvalue()).json() == {
        "text": "Built an API."
    }
    assert send("document", headers=headers, content=b"invalid").status_code == 422


def test_browse(send):
    assert send("status", method="GET").json()["indexed"] == 0
    job = Job(
        job_id="lever:zoox:15",
        company="Example",
        title="Backend intern",
        source="lever",
        location="India",
        description="Python required.",
    )
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch([job], []), None)
    hit = send("jobs", dict(query="backend", location="India")).json()["jobs"][0]
    assert hit["job_id"] == job.job_id
    assert send("detail?job_id=" + job.job_id, {}).json()["description"] == job.description
    assert send("detail?job_id=job-999", {}).status_code == 404


def test_ollama_unavailable(send, monkeypatch):
    async def unavailable(self, provider):
        return [], "unavailable"

    monkeypatch.setattr(web.Router, "available", unavailable)
    report = send(data=dict(DATA, model=LOCAL)).json()
    assert report["findings"][0]["relation"] == "direct"
    assert len(report["calls"]) == 2
    assert not any(c["valid"] for c in report["calls"])


def test_cloud_requires_single_use_preview(send, monkeypatch):
    calls = []

    async def fake(self, req, **kwargs):
        calls.append(req.model)
        return Result(provider="groq", requested=req.model, task=req.task, error="downtime")

    monkeypatch.setattr(web.Router, "run", fake)
    monkeypatch.setenv("GROQ_API_KEY", "test-private")
    data = dict(DATA, model=GROQ[0])
    assert send(data=data).status_code == 403
    monkeypatch.setattr(web, "CLOUD_ENABLED", True)
    preview = send(data=data)
    assert "test-private" not in preview.text
    assert len(preview.json()["preview"]) == 2
    assert (
        send(
            data=dict(data, approval=preview.json()["token"], experience="Different")
        ).status_code
        == 409
    )
    approved = dict(data, approval=send(data=data).json()["token"])
    assert calls == []
    assert send(data=approved).status_code == 200
    assert send(data=approved).status_code == 409
    assert calls == [GROQ[0]] * 2


@pytest.mark.parametrize(
    ("description", "experience", "relation", "priority"),
    [
        ("We use AI coding tools daily.", "AI-assisted development", None, None),
        (
            "Build LLM features with retrieval and tool calling.",
            "AI-assisted development",
            "missing",
            None,
        ),
        (
            "React or Next.js experience is useful.",
            "Built a React dashboard.",
            "direct",
            "preferred",
        ),
        ("Python and PostgreSQL required.", "Built a Python API.", "partial", "mandatory"),
        ("Must be enrolled.", "Built a Python API.", "review", "mandatory"),
        (
            "AI features using language models, retrieval, structured outputs "
            "and tool calling.",
            "AI-assisted development",
            "missing",
            None,
        ),
        ("Python required.", "Skills: Python", "partial", "mandatory"),
    ],
)
def test_portfolio_cases(send, description, experience, relation, priority):
    rows = send(data=dict(description=description, experience=experience)).json()["findings"]
    if not relation:
        assert rows == []
        return
    assert rows[0]["relation"] == relation
    if priority:
        assert rows[0]["requirement"]["priority"] == priority
    if relation == "direct":
        assert rows[0]["evidence"][0]["body"] == experience
        assert "Check: Next.js" not in rows[0]["explanation"]


def test_late_evidence_survives_preview(send, monkeypatch):
    async def unavailable(self, provider):
        return [], "unavailable"

    monkeypatch.setattr(web.Router, "available", unavailable)
    skills = ["Python", "Java", "Docker", "AWS", "React", "Linux", "Git", "Node.js"]
    description = "\n".join(f"{s} required." for s in skills)
    last = "Implemented an Express API in Node.js."
    experience = "\n".join([f"Used {s}." for s in skills[:-1]] + [last])
    response = send(data=dict(description=description, experience=experience, model=LOCAL))
    row = response.json()["findings"][-1]
    assert row["relation"] == "direct"
    assert row["evidence"][0]["body"] == last


def test_review_and_shortlist(send):
    text = "Built a Python service."
    extracted = send("profile", {"experience": text}).json()
    assert extracted["skills"] == ["Python"]
    query = dict(
        experience=text,
        skills=extracted["skills"],
        roles=["Backend"],
        locations=["India"],
        level="intern",
    )
    assert send("shortlist", query).json()["matches"] == []
    jobs = [
        Job(
            job_id=f"lever:zoox:{i}",
            company=f"Company {i}",
            source="lever",
            title=title,
            location=place,
            description=desc,
        )
        for i, (title, place, desc) in enumerate(
            [
                ("Backend Intern", "United States", "Python required."),
                ("Senior Backend Intern", "India", "Python required."),
                ("Backend Intern", "India", "Python is not used."),
                ("Backend Intern", "India", "Java required."),
                *[("Backend Intern", "India", "Python preferred.")] * 4,
            ]
        )
    ]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(jobs, []), None)
    result = send("shortlist", query).json()
    ids = [m["job"]["job_id"] for m in result["matches"]]
    assert ids == ["lever:zoox:4", "lever:zoox:5", "lever:zoox:6"]
    assert all(result["last_seen"][i] for i in ids)
    query["skills"] = ["Java"]
    corrected = send("shortlist", query).json()["matches"]
    assert [m["job"]["job_id"] for m in corrected] == ["lever:zoox:3"]


def test_sections_and_citations(send):
    description = """About us
Our internal stack uses Java.
About the role
Build Python APIs.
Required skills
React or Next.js
Preferred qualifications
Docker
Education
Bachelor's degree
Benefits
Free AWS classes"""
    experience = """Skills: Python, React, AWS
Projects
Built an interface in React.
Work experience
Developed a Python API.
Education
Bachelor's degree in engineering"""
    report = send(data=dict(description=description, experience=experience)).json()
    parts = report["structure"]["passages"]
    assert [p["section"] for p in parts] == [
        "company",
        "role",
        "requirements",
        "preferred",
        "education",
        "benefits",
    ]
    assert all(p["text"] in description.splitlines()[p["source_line"] - 1] for p in parts)
    rows = report["findings"]
    assert len(rows) == 4
    assert rows[0]["evidence"][0]["section"] == "experience"
    assert rows[1]["requirement"]["operator"] == "any"
    assert rows[1]["relation"] == "direct"
    assert rows[1]["evidence"][0]["eid"] == "E3"
    assert rows[2]["requirement"]["priority"] == "preferred"
    assert rows[3]["relation"] == "review" and rows[3]["evidence"][0]["section"] == "education"


def compare_fixture():
    jobs = [
        Job(
            job_id=f"lever:zoox:{i}",
            company=f"Example {i}",
            source="lever",
            title="Backend Intern",
            location="India",
            description=d,
        )
        for i, d in enumerate(
            [
                "About us\nWe use Python.\nRequirements\nJava",
                "Required skills\nPython",
                "Preferred skills\nPython\nRequirements\nJava",
            ]
        )
    ]
    with storage.connect() as db:
        storage.save(db, "lever:zoox", Batch(jobs, []), None)
    return dict(
        experience="Projects\nBuilt a Python API.",
        skills=["Python"],
        roles=["Backend"],
        locations=["India"],
        level="intern",
    )


def test_rerank_preview_and_replay(send, monkeypatch):
    from career_agent.llm.base import Ordering

    data = compare_fixture()
    assert [m["job"]["company"] for m in send("shortlist", data).json()["matches"]] == [
        "Example 1",
        "Example 2",
    ]
    data["model"] = GROQ[0]
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-key")
    monkeypatch.setattr(web, "CLOUD_ENABLED", True)
    calls = []

    async def fake(self, req, **kwargs):
        calls.append(req.task)
        return Result(
            provider="groq",
            requested=req.model,
            task=req.task,
            valid=True,
            value=Ordering(order=[2, 1]),
        )

    monkeypatch.setattr(web.Router, "run", fake)
    preview = send("shortlist", data).json()
    assert len(preview["preview"]) == 1 and not calls
    assert (
        send(
            "shortlist", dict(data, approval=preview["token"], experience="Changed")
        ).status_code
        == 409
    )
    approved = dict(data, approval=send("shortlist", data).json()["token"])
    assert send("shortlist", approved).json()["matches"][0]["job"]["company"] == "Example 2"
    assert send("shortlist", approved).status_code == 409
    assert calls == ["rerank"]


def test_invalid_order_and_vector_fallback(send, monkeypatch):
    from career_agent import retrieval
    from career_agent.llm.base import Ordering

    def unavailable():
        raise FileNotFoundError

    async def fake(self, req, **kwargs):
        return Result(
            provider="ollama",
            requested=req.model,
            task=req.task,
            valid=True,
            value=Ordering(order=[2, 2]),
        )

    monkeypatch.setattr(retrieval, "encoder", unavailable)
    monkeypatch.setattr(web.Router, "run", fake)
    data = compare_fixture()
    result = send("shortlist", dict(data, model=LOCAL, vectors=True)).json()
    assert result["matches"][0]["job"]["company"] == "Example 1"
    assert "MiniLM unavailable" in result["method"] and "invalid order" in result["method"]
