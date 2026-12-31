"""Local setup checks use only synthetic catalogs."""

import os
import subprocess
import sys

import httpx
import pytest

from career_agent.llm import local
from career_agent.llm.base import LOCAL


def test_inventory_ignores_remote_aliases():
    rows = [
        {"name": "lab/large:8b"},
        {"name": "lab/large:8b"},
        {"name": "external:cloud"},
        {"name": "proxy", "remote_host": "https://example.org"},
        {"name": "alias", "remote_model": "remote"},
        {"name": "bad\nname"},
        {},
    ]
    assert local.local_tags({"models": rows}) == ["lab/large:8b"]


@pytest.mark.parametrize("name", ["rules", "mock", "test:cloud", "", "a b"])
def test_invalid_model(monkeypatch, name):
    monkeypatch.setenv("CAREER_AGENT_MODEL", name)
    with pytest.raises(ValueError):
        local.local_model()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org:11434",
        "http://localhost:65536",
        "http://127.0.0.1:0",
        "http://localhost:12/other",
    ],
)
def test_invalid_endpoint(monkeypatch, url):
    monkeypatch.setenv("CAREER_AGENT_ENDPOINT", url)
    with pytest.raises(ValueError):
        local.endpoint()


def test_check_never_sends_prompt(monkeypatch, capsys):
    def response(req):
        assert req.method == "GET" and req.url.path == "/api/tags"
        assert not req.content and "authorization" not in req.headers
        return httpx.Response(200, json={"models": [{"name": LOCAL}]})

    client = httpx.Client(transport=httpx.MockTransport(response))
    monkeypatch.setattr(local.httpx, "Client", lambda **kwargs: client)
    local.main()
    assert "* " + LOCAL in capsys.readouterr().out


def test_startup_registry():
    env = dict(
        os.environ,
        CAREER_AGENT_MODEL="lab/large:8b",
        CAREER_AGENT_ENDPOINT="http://localhost:11500",
    )
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from career_agent.llm.base import LOCAL, MODELS
from career_agent.llm.router import ROOTS
assert LOCAL == 'lab/large:8b' and MODELS[LOCAL] == 'ollama'
assert ROOTS['ollama'] == 'http://localhost:11500/api'
""",
        ],
        env=env,
        check=True,
    )
    env["CAREER_AGENT_MODEL"] = "openai/gpt-oss-120b"
    result = subprocess.run(
        [sys.executable, "-c", "import career_agent.llm.base"], env=env, capture_output=True
    )
    assert result.returncode and b"conflicts with a cloud ID" in result.stderr


def test_interactive_example(tmp_path, monkeypatch):
    from pathlib import Path

    app = pytest.importorskip("streamlit.testing.v1")
    index = tmp_path / "no-job-index.sqlite3"
    monkeypatch.setenv("CAREER_DB", str(index))
    example = Path(__file__).resolve().parents[1] / "demo.py"
    ui = app.AppTest.from_file(str(example), default_timeout=20).run()
    assert not ui.exception
    ui.radio[0].set_value("Try a fictional example").run()
    assert ui.subheader[2].value == "Worth applying"
    ui.toggle[0].set_value(True).run()
    assert ui.subheader[2].value == "Stretch opportunity"
    ui.checkbox[2].check().run()
    assert ui.subheader[2].value == "Strong opportunity"
    assert not index.exists()


def test_custom_local_chat(monkeypatch):
    pytest.importorskip("langchain_ollama")
    from career_agent.local_model import Planner, Settings

    monkeypatch.setenv("CAREER_AGENT_MODEL", "lab/large:8b")
    monkeypatch.setenv("CAREER_AGENT_ENDPOINT", "http://localhost:11500")
    planner = Planner(Settings())
    assert planner.llm.model == "lab/large:8b"
    assert planner.llm.base_url == "http://localhost:11500"
    assert planner.llm.reasoning is None


def test_quick_check_uses_only_current_input():
    from pathlib import Path

    app = pytest.importorskip("streamlit.testing.v1")
    ui = app.AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "demo.py"), default_timeout=20
    ).run()
    ui.text_area[0].input("Python required.\nAWS preferred.").run()
    assert not ui.subheader
    ui.text_area[1].input("Built a Python API.").run()
    assert not ui.exception and not ui.button
    assert any("1 of 1" in m.value for m in ui.markdown)
    assert any("Built a Python API." in m.value for m in ui.text)
    ui.radio[0].set_value("Try a fictional example").run()
    ui.checkbox[0].uncheck()
    ui.checkbox[1].uncheck().run()
    assert not ui.exception and not ui.button and len(ui.subheader) == 2
    assert any("Without evidence" in i.value for i in ui.info)
