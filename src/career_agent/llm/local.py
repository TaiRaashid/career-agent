"""Shared loopback-only Ollama settings and a read-only model inventory."""

import os
import re

import httpx

DEFAULT_MODEL = "qwen3.5:2b"
DEFAULT_ENDPOINT = "http://127.0.0.1:11434"


def valid_name(name):
    return (
        isinstance(name, str)
        and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/:-]{0,199}", name))
        and "cloud" not in name.lower()
        and name.lower() not in {"mock", "rules"}
    )


def local_model():
    name = os.getenv("CAREER_AGENT_MODEL", DEFAULT_MODEL)
    if not valid_name(name):
        raise ValueError("Set CAREER_AGENT_MODEL to a local Ollama model tag.")
    return name


def endpoint():
    url = os.getenv("CAREER_AGENT_ENDPOINT", DEFAULT_ENDPOINT)
    if not re.fullmatch(r"http://(localhost|127\.0\.0\.1):\d{1,5}", url) or not (
        0 < int(url.rsplit(":", 1)[1]) <= 65535
    ):
        raise ValueError("CAREER_AGENT_ENDPOINT must be a loopback HTTP URL with a valid port.")
    return url


def local_tags(data):
    return sorted(
        {
            row["name"]
            for row in data["models"]
            if isinstance(row, dict)
            and valid_name(row.get("name"))
            and not row.get("remote_host")
            and not row.get("remote_model")
        }
    )


def main():
    """Inspect the local server without loading weights, pulling models or sending prompts."""
    from .base import LOCAL

    url = endpoint()
    print(f"Local Ollama {url} | configured model {LOCAL}")
    try:
        with httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as client:
            response = client.get(url + "/api/tags")
            response.raise_for_status()
            names = local_tags(response.json())
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise SystemExit(
            "Cannot list local models. Check Ollama and CAREER_AGENT_ENDPOINT."
        ) from None
    for name in names:
        print(("* " if name == LOCAL else "  ") + name)
    if LOCAL not in names:
        raise SystemExit(
            "Configured model missing. Set CAREER_AGENT_MODEL to an installed tag."
        )
    print("Model listed. Test structured output in AI evaluation using a synthetic case.")


if __name__ == "__main__":
    main()
