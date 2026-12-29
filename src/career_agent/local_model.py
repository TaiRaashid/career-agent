"""Loopback inference. Only application preparation accepts reviewed excerpts."""

import asyncio
from threading import Lock
from typing import Literal

import httpx
from langchain_ollama import ChatOllama
from langsmith import tracing_context
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_GATE = Lock()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CAREER_AGENT_")
    model: str = Field("qwen3.5:2b", pattern=r"^[\w./:-]+$")
    endpoint: str = Field(
        "http://127.0.0.1:11434", pattern=r"^http://(localhost|127\.0\.0\.1):\d{1,5}$"
    )
    temperature: float = Field(0.1, ge=0, le=1)
    method: Literal["schema", "native", "hybrid"] = "schema"
    candidates: int = Field(120, ge=1, le=500)
    deterministic: bool = False
    page_size: int = Field(50, ge=1, le=50)
    context: int = Field(4096, ge=512, le=8192)
    output: int = Field(96, ge=16, le=512)
    draft_output: int = Field(320, ge=64, le=768)
    draft_timeout: float = Field(65, gt=0, le=150)
    timeout: float = Field(35, gt=0)
    models: int = Field(5, ge=0, le=10)
    tools: int = Field(8, ge=1, le=20)
    refinements: int = Field(2, ge=0, le=5)
    seconds: float = Field(120, gt=0)
    history: str = "agent-history.sqlite3"


class Action(BaseModel, extra="forbid"):
    """Choose a retrieval method and a short job query."""

    tool: Literal["search_jobs", "match_jobs"]
    query: str = Field(min_length=1, max_length=60, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9 +.#-]*$")


class Planner:
    def __init__(self, config: Settings):
        self.config = config
        self.llm = ChatOllama(
            model=config.model,
            base_url=config.endpoint,
            reasoning=False,
            temperature=config.temperature,
            num_ctx=config.context,
            num_predict=config.output,
            client_kwargs={
                "timeout": config.timeout,
                "trust_env": False,
                "follow_redirects": False,
            },
        )

    async def healthy(self):
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                r = await client.get(self.config.endpoint + "/api/tags")
                r.raise_for_status()
                return any(
                    m["name"] == self.config.model
                    and "cloud" not in m["name"].lower()
                    and not m.get("remote_host")
                    for m in r.json()["models"]
                )
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return False

    async def generate(self, prompt, schema):
        if not await self.healthy():
            raise ConnectionError("Local model unavailable")
        async with asyncio.timeout(self.config.draft_timeout):
            while not _GATE.acquire(blocking=False):
                await asyncio.sleep(0.1)
            try:
                with tracing_context(enabled=False):
                    return await self.llm.with_structured_output(
                        schema, method="json_schema"
                    ).ainvoke(prompt)
            finally:
                _GATE.release()

    async def choose(self, goal, previous, count, native=None):
        if native is None:
            native = self.config.method == "native"
        prompt = (
            "Choose one action. For a specific goal use search_jobs with ONE exact "
            "role or technology from the goal. For general resume ranking or exhausted "
            "search use match_jobs with query software engineer. No locations. "
            "After a miss choose a different alias or skill. "
            f"Goal: {goal[:600]}\nFeedback: {str(previous)[:900]}. Eligible: {count}."
        )
        if isinstance(previous, dict) and previous.get("previous"):
            prompt = (
                f"Goal: {goal[:600]}\nEvidence: {str(previous)[:950]}\n"
                f"Only {count} eligible so far. Choose a DIFFERENT strategy. "
                "If keyword pages already covered the goal, choose match_jobs "
                "to rank the profile (query: software engineer). Otherwise use "
                "search_jobs with a new, broader job synonym. Never repeat a query."
            )
        async with asyncio.timeout(self.config.timeout):
            while not _GATE.acquire(blocking=False):
                await asyncio.sleep(0.1)
            try:
                with tracing_context(enabled=False):
                    if native:
                        raw = await self.llm.bind_tools([Action]).ainvoke(prompt)
                        if len(raw.tool_calls) != 1 or raw.tool_calls[0]["name"] != "Action":
                            raise ValueError("Expected one native Action")
                        action = Action.model_validate(raw.tool_calls[0]["args"])
                    else:
                        out = await self.llm.with_structured_output(
                            Action, method="json_schema", include_raw=True
                        ).ainvoke(prompt)
                        raw = out["raw"]
                        action = Action.model_validate(out["parsed"])
                    return action, (raw.usage_metadata or {}).get("total_tokens")
            finally:
                _GATE.release()
