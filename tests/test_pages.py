import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import aiohttp
import pytest

from career_agent import catalog, pages, storage

URL = "https://example.org/careers"
HTML = """
<a href="/jobs/42">Job</a>
<a href="https://jobs.ashbyhq.com/acorn/42">ATS</a>
<script type="application/ld+json">
{"@graph":[{"@type":"JobPosting","url":"/jobs/42","title":"Systems Intern",
"datePosted":"2026-01-02","hiringOrganization":{"name":"Acorn"},
"jobLocation":{"address":{"addressLocality":"Pune"}},"description":"<p>Build APIs</p>"}]}
</script>"""


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/jobs",
        "https://[::1]/",
        "https://localhost/",
        "http://example.org/jobs",
        "https://secret@example.org/jobs",
        "https://example.org:8443/",
        "https://example.internal/",
        "https://example.org/jobs?token=value",
        "https://www.linkedin.com/jobs",
        "https://jobs.lever.co/acorn",
    ],
)
def test_rejected_url(url):
    with pytest.raises(ValueError):
        pages.validate(url)


@pytest.mark.parametrize(
    "ip",
    [
        "0.0.0.0",
        "10.1.1.2",
        "127.0.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "fc00::1",
        "fe80::1",
        "::1",
        "::ffff:10.1.1.2",
        "224.0.0.1",
    ],
)
def test_nonpublic_ips(ip):
    assert not pages.trusted_ip(ip)


def test_mixed_dns(monkeypatch):
    async def answers(*args, **kwargs):
        return [{"host": "8.8.8.8"}, {"host": "10.10.10.10"}]

    monkeypatch.setattr(aiohttp.ThreadedResolver, "resolve", answers)

    async def run():
        with pytest.raises(ValueError, match="DNS"):
            await pages.PublicResolver().resolve("example.org")

    asyncio.run(run())


@pytest.mark.parametrize(
    "status,body", [(302, b""), (403, b""), (200, b"captcha"), (200, b"x" * 100)]
)
def test_limits_and_no_redirects(monkeypatch, status, body):
    monkeypatch.setenv("CAREER_PAGE_BYTES", "80")

    async def chunks(n):
        yield body

    @asynccontextmanager
    async def get(url, allow_redirects):
        assert allow_redirects is False
        yield SimpleNamespace(
            status=status,
            content_type="text/html",
            content_length=None,
            headers={"Location": "https://127.0.0.1/"},
            content=SimpleNamespace(iter_chunked=chunks),
        )

    with pytest.raises(ValueError):
        asyncio.run(pages.read(SimpleNamespace(get=get), URL))


def test_authorized_extraction_and_robots(monkeypatch, tmp_path):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "index.sqlite3"))
    monkeypatch.setenv("CAREER_ALLOWED_URLS", URL + " https://example.org/jobs/42")
    monkeypatch.setenv("CAREER_DEPTH", "1")
    calls = []

    async def read(session, url, robots=False):
        calls.append(url)
        return "User-agent: *\nDisallow: /jobs/" if robots else HTML

    async def delay(*args):
        pass

    async def verify(board, automatic):
        assert automatic and board.key == "ashby:acorn"
        return board.key

    monkeypatch.setattr(pages, "read", read)
    monkeypatch.setattr(pages, "throttle", delay)
    monkeypatch.setattr(catalog, "verify", verify)
    result = asyncio.run(catalog.discover_pages(URL))
    assert result["boards"] == ["ashby:acorn"]
    assert calls == ["https://example.org/robots.txt", URL]
    assert "Robots" in result["errors"][0]
    assert storage.search("systems").jobs[0].location == "Pune"
    assert "https://example.org/jobs/42" in result["pages"][0]["links"]
    assert asyncio.run(catalog.discover_pages("https://example.org/private"))["errors"]
    assert len(calls) == 2


def test_brave_only_sends_role(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "fixture")

    async def request(client, url, **kwargs):
        assert url == "https://api.search.brave.com/res/v1/web/search"
        assert kwargs["params"] == {"q": "intern careers jobs", "count": 10}
        return {"web": {"results": [{"url": URL}, {"url": "http://localhost"}]}}

    monkeypatch.setattr(catalog, "request", request)
    assert asyncio.run(catalog.Brave().links("intern")) == [URL]
