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
