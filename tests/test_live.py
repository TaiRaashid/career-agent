"""Public API contracts exercised entirely through HTTPX MockTransport."""

import asyncio
from functools import partial

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from career_agent import discovery
from career_agent.registry import Board
from career_agent.server import mcp


@pytest.fixture
def greenhouse():
    return {
        "id": 42,
        "title": "Backend Engineer",
        "content": "&lt;p&gt;Build Python &amp;amp; SQL services&lt;/p&gt;",
        "absolute_url": "https://example.org/jobs/42",
        "location": {"name": "Remote, India"},
        "first_published": "2025-01-01T12:00:00Z",
    }


@pytest.fixture
def lever():
    return {
        "id": "abc-123",
        "text": "Systems Intern",
        "categories": {"location": "London"},
        "descriptionPlain": "Develop drivers.",
        "lists": [{"text": "Skills", "content": "<li>Rust</li>"}],
        "hostedUrl": "https://example.org/abc-123",
        "applyUrl": "https://example.org/abc-123/apply",
        "createdAt": 1700000000000,
    }


@pytest.fixture
def mock_boards(monkeypatch):
    monkeypatch.setattr(
        discovery,
        "registered_boards",
        lambda: (
            Board(company="Acorn", provider="greenhouse", board="acorn"),
            Board(company="Finch", provider="lever", board="finch"),
        ),
    )

    async def no_delay(request):
        pass

    monkeypatch.setattr(discovery, "pace", no_delay)

    def install(handler):
        monkeypatch.setattr(
            discovery,
            "AsyncClient",
            partial(httpx.AsyncClient, transport=httpx.MockTransport(handler)),
        )

    return install


def call(tool="search_jobs", **args):
    async def run():
        async with Client(mcp) as client:
            return (await client.call_tool(tool, {"mode": "live", **args})).data

    return asyncio.run(run())


def test_mcp_normalization_and_detail_routing(mock_boards, greenhouse, lever):
    routes = {
        "https://boards-api.greenhouse.io/v1/boards/acorn/jobs?content=true": {
            "jobs": [greenhouse, greenhouse]
        },
        "https://api.lever.co/v0/postings/finch?mode=json": [lever],
        "https://boards-api.greenhouse.io/v1/boards/acorn/jobs/42": greenhouse,
        "https://api.lever.co/v0/postings/finch/abc-123": lever,
    }

    def handler(request):
        assert request.method == "GET"
        assert request.extensions["timeout"]["read"] == 20
        return httpx.Response(200, json=routes.pop(str(request.url)))

    mock_boards(handler)
    result = call()
    assert not result.errors
    first, second = result.jobs
    assert first.job_id == "greenhouse:acorn:42"
    assert second.job_id == "lever:finch:abc-123"
    assert first.external_id == "42"
    assert first.posted_at.year == 2025
    assert first.retrieved_at.tzinfo
    assert str(first.application_url) == greenhouse["absolute_url"]
    assert second.posted_at is None and second.skills is None
    assert str(second.application_url) == lever["applyUrl"]
    assert str(second.source_url) == lever["hostedUrl"]
    assert (
        call("get_job_details", job_id=first.job_id).description
        == "Build Python & SQL services"
    )
    assert (
        call("get_job_details", job_id=second.job_id).description
        == "Develop drivers.\nSkills\nRust"
    )
    assert not routes


def test_combined_filters_and_board_selection(mock_boards, greenhouse):
    def handler(request):
        assert request.url.host == "boards-api.greenhouse.io"
        return httpx.Response(200, json={"jobs": [greenhouse]})

    mock_boards(handler)
    filters = dict(title="BACK", location=" india ", company="Cor", keywords=["sql", "PYTHON"])
    assert len(call(**filters).jobs) == 1
    for field, value in [
        ("keywords", ["sql", "java"]),
        ("title", "intern"),
        ("location", "UK"),
    ]:
        assert not call(**{**filters, field: value}).jobs


@pytest.mark.parametrize(
    "response,reason",
    [
        (httpx.Response(404), "HTTP 404"),
        (httpx.Response(429, headers={"Retry-After": "60"}), "HTTP 429"),
        (httpx.Response(200, text="<html>"), "invalid JSON"),
        (httpx.Response(200, json={"jobs": {}}), "invalid response shape"),
    ],
)
def test_partial_failure(mock_boards, lever, response, reason):
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "api.lever.co":
            return httpx.Response(200, json=[lever])
        return response

    mock_boards(handler)
    result = call()
    assert result.errors == [f"greenhouse:acorn: {reason}"]
    assert [job.company for job in result.jobs] == ["Finch"]
    assert len(calls) == 2


def test_malformed_rows_keep_valid_sparse_postings(mock_boards):
    rows = [None, {}, {"id": "bad", "text": " "}, {"id": "ok", "text": "Developer"}]
    mock_boards(lambda request: httpx.Response(200, json=rows))
    result = call(company="Finch")
    assert result.errors == ["lever:finch: skipped 3 invalid postings"]
    (job,) = result.jobs
    assert job.location is job.application_url is job.posted_at is None


def test_retries_are_bounded_and_never_fall_back(mock_boards):
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "api.lever.co":
            raise httpx.ReadTimeout("offline")
        return httpx.Response(503)

    mock_boards(handler)
    result = call()
    assert not result.jobs
    assert result.errors == ["greenhouse:acorn: HTTP 503", "lever:finch: ReadTimeout"]
    assert len(calls) == 4


def test_recovery_after_transient_error(mock_boards, lever):
    responses = iter([httpx.Response(502), httpx.Response(200, json=[lever])])
    mock_boards(lambda request: next(responses))
    result = call(company="Finch")
    assert len(result.jobs) == 1 and not result.errors


def test_detail_errors(mock_boards):
    mock_boards(lambda request: httpx.Response(404))
    with pytest.raises(ToolError, match="HTTP 404"):
        call("get_job_details", job_id="greenhouse:acorn:42")
    with pytest.raises(ToolError, match="Unknown job ID"):
        call("get_job_details", job_id="lever:other:abc")
    with pytest.raises(ToolError, match="mode"):
        call("get_job_details", job_id="job-001")


def test_concurrent_board_limit(mock_boards, monkeypatch):
    active = peak = 0

    async def handler(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        return httpx.Response(200, json=[])

    monkeypatch.setattr(
        discovery,
        "registered_boards",
        lambda: tuple(
            Board(company="Test", provider="lever", board=f"board{i}") for i in range(6)
        ),
    )
    mock_boards(handler)
    assert not call().errors
    assert peak == discovery.CONCURRENCY
