"""Explicit download of two pinned public files. No candidate inputs."""

import httpx

from career_agent.retrieval import FILES, FOLDER, REV, verified_file

if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        url = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REV}/{name}"
        response = httpx.get(url, follow_redirects=True, timeout=120)
        response.raise_for_status()
        (FOLDER / name.split("/")[-1]).write_bytes(verified_file(response.content, name))
