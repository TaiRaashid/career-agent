"""Bounded read-only LangGraph. Checkpoints deliberately omit working memory."""

import asyncio
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from time import monotonic
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from . import agent_tools
from .geography import CONFIRMED, FOREIGN, WORLD
from .local_model import Action, Planner, Settings
from .matching import EARLY, Match, Results
from .models import Job, SearchResults
from .profile import Profile


@dataclass
class Run:
    goal: str
    profile: Profile | None
    models: int
    tools: int
    refinements: int
    deadline: float
    id: str = field(default_factory=lambda: uuid4().hex)
    preferences: dict = field(default_factory=dict)
    strategy: list[Action] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    retrieved: set[str] = field(default_factory=set)
    evaluated: set[str] = field(default_factory=set)
    shortlist: dict[str, Match] = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    final: list[Match] = field(default_factory=list)
    fallback: bool = False
    tool: str = ""
    args: dict = field(default_factory=dict)
    calls: int = 0
    valid_actions: int = 0


class State(TypedDict):
    run: Run
    route: str


def acceptable(s, item):
    j = item.job
    if j.source == "sample" or item.location_status not in (CONFIRMED, WORLD):
        return False
    if s.preferences["remote"] and j.remote is not True:
        return False
    title = j.title.lower()
    if s.profile.level == "intern" and not re.search(r"\bintern(ship)?\b", title):
        return False
    if s.profile.level == "entry" and (
        not re.search(EARLY, title) or re.search(r"\bintern(ship)?\b", title)
    ):
        return False
    if s.preferences["roles"] and not any(
        re.search(pattern, title) for pattern in s.preferences["roles"]
    ):
        return False
    cues = " ".join(
        [title, *item.matched_skills, *item.other_skills_mentioned, *(j.skills or ())]
    ).lower()
    return all(re.search(r"\b" + skill + r"\b", cues) for skill in s.preferences["skills"])


def ranked(s):
    def key(m):
        date = m.job.posted_at
        fresh = date.toordinal() if date and s.preferences.get("recent") else 0
        student = s.preferences.get("student") and bool(
            re.search(r"\b(student|intern(ship)?|campus)\b", m.job.title, re.I)
        )
        return (-int(bool(student)), -fresh, -m.score, m.job.job_id)

    return sorted(s.shortlist.values(), key=key)[:10]


class Workflow:
    def __init__(self, s, config, planner, gateway, text, db, progress):
        self.s = s
        self.config = config
        self.planner = planner
        self.gateway = gateway
        self.text = text
        self.db = db
        self.progress = progress
        self.seen = set()
        self.page = []
        self.next = "finish"
        self.result = None

    def record(self, node, start, ok=True, count=None, tokens=None, observed=None):
        s = self.s
        event = dict(
            run_id=s.id,
            node=node,
            tool=observed or s.tool
            if node in ("execute_mcp_tool", "validate_arguments", "observe")
            else None,
            arguments={
                k: v if k in {"mode", "limit"} else "[redacted]" for k, v in s.args.items()
            }
            if node == "execute_mcp_tool"
            else {},
            ms=round((monotonic() - start) * 1000),
            model_calls=s.calls,
            valid_actions=s.valid_actions,
            planning=self.config.method if node == "strategy" else None,
            tokens=tokens,
            success=ok,
            count=count,
            fallback=s.fallback,
            remaining=[
                s.models,
                s.tools,
                s.refinements,
                round(max(0, s.deadline - monotonic()), 2),
            ],
            shortlisted=len(s.shortlist),
        )
        s.history.append(event)
        self.db.execute(
            "INSERT INTO events VALUES(?,?,?)", (s.id, len(s.history), json.dumps(event))
        )
        self.db.commit()
        self.progress(event)

    def request(self, name, **args):
        self.s.tool, self.s.args = name, args
        self.next = "select_tool"

    def receive_goal(self, s):
        if not s.goal.strip():
            s.errors.append("Enter a job search goal.")
        elif s.profile is not None:
            self.next = "validate_candidate"
        elif self.text and self.text.strip():
            self.request("process_resume", text=self.text)
        else:
            s.errors.append("Provide a resume or reviewed profile.")

    def validate_candidate(self, s):
        s.profile = Profile.model_validate(s.profile.model_dump())
        if not s.profile.skills and not s.profile.roles:
            s.errors.append("Add recognized skills or target roles.")
        elif s.profile.locations and {x.lower() for x in s.profile.locations} != {"india"}:
            s.errors.append("Agent Mode supports India only. Review location preferences.")
        else:
            self.next = "interpret_intent"

    def interpret_intent(self, s):
        g = s.goal.lower()
        if FOREIGN.search(g) or re.search(r"\b(non.remote|on.site only|not remote)\b", g):
            s.errors.append("Use an India or worldwide goal without conflicting filters.")
            return
        roles = [
            p for p in [r"back[ -]?end", r"full[ -]?stack", r"front[ -]?end"] if re.search(p, g)
        ]
        if not roles and re.search(r"\bdevelopers?\b", g):
            roles = ["developer"]
        skills = [
            x
            for x in ["python", "fastapi", "java", "rust", "javascript", "react"]
            if re.search(r"\b" + x + r"\b", g)
        ]
        level = (
            "intern"
            if re.search(r"\bintern(ship)?s?\b", g)
            else (
                "entry"
                if re.search(r"entry.level|fresher|graduate|junior", g)
                else s.profile.level
            )
        )
        s.preferences = dict(
            remote=bool(re.search(r"\bremote\b", g)),
            recent="recent" in g or "latest" in g,
            student="student" in g,
            roles=roles,
            skills=skills,
            level=level,
        )
        if level != s.profile.level and s.profile.level != "any":
            s.errors.append("Goal conflicts with selected experience level.")
            return
        targets = [p.replace("[ -]?", " " if p.startswith("full") else "") for p in roles]
        s.profile = s.profile.model_copy(
            update={"locations": ["India"], "level": level, "roles": s.profile.roles or targets}
        )
        self.request("get_source_status")

    async def strategy(self, s):
        tokens = None
        if s.models and not s.fallback:
            try:
                if not s.calls and not await self.planner.healthy():
                    raise ConnectionError
                s.models -= 1
                s.calls += 1
                action, tokens = await self.planner.choose(s.goal, s.strategy, len(s.shortlist))
                action = Action.model_validate(action)
                s.valid_actions += 1
                if action in s.strategy:
                    raise ValueError
            except Exception as exc:
                s.errors.append(f"Local planning failed ({type(exc).__name__}).")
                s.fallback = True
        else:
            s.fallback = True
        if s.fallback:
            action = Action(tool="match_jobs", query="software engineer")
        s.strategy.append(action)
        if action.tool == "search_jobs" and s.tools >= 2:
            self.request("search_jobs", mode="indexed", query=action.query, limit=40)
        else:
            roles = s.profile.roles or ([] if s.fallback else [action.query])
            self.match(s.profile.model_copy(update={"roles": roles}))
        return tokens

    def match(self, profile, **kwargs):
        self.request("match_jobs", profile=profile.model_dump(mode="json"), limit=50, **kwargs)

    def select_tool(self, s):
        if s.tools:
            self.next = "validate_arguments"

    def validate_arguments(self, s):
        self.gateway.validate(s.tool, s.args, s.retrieved, self.text)
        signature = (s.tool, json.dumps(s.args, sort_keys=True))
        if signature in self.seen:
            s.errors.append("Stopped repeated call.")
            return
        self.seen.add(signature)
        self.next = "execute_mcp_tool"

    async def execute_mcp_tool(self, s):
        s.tools -= 1
        self.result = await self.gateway.call(s.tool, s.args)
        self.next = "observe"
        return len(self.result.get("matches", self.result.get("jobs", [1])))

    def observe(self, s):
        data = self.result
        if s.tool == "process_resume":
            s.profile = Profile.model_validate(data)
            self.next = "validate_candidate"
        elif s.tool == "get_source_status":
            s.coverage["indexed"] = data["indexed"]
            if data["indexed"]:
                self.next = "strategy"
            else:
                s.errors.append("Index empty. Run career-ingest separately.")
        elif s.tool == "search_jobs":
            self.page = [
                j.job_id
                for j in SearchResults.model_validate(data).jobs
                if j.source != "sample"
            ]
            s.retrieved.update(self.page)
            if self.page:
                self.match(s.profile, job_ids=self.page)
            else:
                self.next = "evaluate_coverage"
        elif s.tool == "match_jobs":
            result = Results.model_validate(data)
            s.coverage["evaluations"] = s.coverage.get("evaluations", 0) + result.evaluated
            s.evaluated.update(s.args.get("job_ids", []))
            for m in result.matches:
                key = m.job.job_id
                if "job_ids" in s.args and key not in s.args["job_ids"]:
                    raise ValueError("Unexpected ID")
                s.retrieved.add(key)
                s.evaluated.add(key)
                if acceptable(s, m):
                    s.shortlist[key] = m
            self.next = "evaluate_coverage"
        else:
            job = Job.model_validate(data)
            if job.job_id != s.args["job_id"]:
                raise ValueError("Detail mismatch")
            self.next = "recommend"

    def evaluate_coverage(self, s):
        s.coverage["eligible"] = len(s.shortlist)
        if len(s.shortlist) < 3 and s.refinements and s.tools and not s.fallback:
            self.next = "refine"
        elif (
            not s.shortlist
            and s.tools
            and not s.fallback
            and all(a.tool == "search_jobs" for a in s.strategy)
        ):
            # FTS requires every token. Recover from over-specific model queries.
            s.fallback = True
            self.match(s.profile)
        elif s.shortlist and s.tools:
            self.request("get_job_details", mode="indexed", job_id=ranked(s)[0].job.job_id)
        else:
            self.next = "recommend"

    def refine(self, s):
        s.refinements -= 1
        self.next = "strategy"

    def recommend(self, s):
        s.final = ranked(s)

    def finish(self, s):
        s.args = {}
        s.final = ranked(s)
        if not s.final and not s.errors:
            s.errors.append("No verified matches. Try broader preferences.")
        self.next = END

    def graph(self):
        graph = StateGraph(State)

        def wrap(name):
            async def node(state):
                start = monotonic()
                observed = self.s.tool
                self.next = "finish"
                try:
                    value = getattr(self, name)(state["run"])
                    if asyncio.iscoroutine(value):
                        value = await value
                    self.record(
                        name,
                        start,
                        not (name == "strategy" and self.s.fallback),
                        count=value if name == "execute_mcp_tool" else None,
                        tokens=value if name == "strategy" else None,
                        observed=observed,
                    )
                except asyncio.CancelledError:
                    self.record(name, start, False)
                    raise
                except Exception as exc:
                    self.s.errors.append(f"{name} failed ({type(exc).__name__}).")
                    self.record(name, start, False)
                    self.next = "finish"
                return {"run": self.s, "route": self.next}

            return node

        graph.add_edge(START, "receive_goal")
        routes = {
            "receive_goal": ["validate_candidate", "select_tool"],
            "validate_candidate": ["interpret_intent"],
            "interpret_intent": ["select_tool"],
            "strategy": ["select_tool"],
            "select_tool": ["validate_arguments"],
            "validate_arguments": ["execute_mcp_tool"],
            "execute_mcp_tool": ["observe"],
            "observe": [
                "validate_candidate",
                "strategy",
                "select_tool",
                "evaluate_coverage",
                "recommend",
            ],
            "evaluate_coverage": ["refine", "select_tool", "recommend"],
            "refine": ["strategy"],
            "recommend": [],
        }
        for name, targets in routes.items():
            graph.add_node(name, wrap(name))
            graph.add_conditional_edges(
                name, lambda state: state["route"], [*targets, "finish"]
            )
        graph.add_node("finish", wrap("finish"))
        graph.add_edge("finish", END)
        return graph.compile()


async def run(
    goal,
    *,
    profile=None,
    text=None,
    config=None,
    planner=None,
    connect=agent_tools.session,
    progress=lambda event: None,
):
    c = config or Settings()
    start = monotonic()
    s = Run(goal, profile, c.models, c.tools, c.refinements, start + c.seconds)
    with closing(sqlite3.connect(c.history)) as db, tracing_context(enabled=False):
        db.execute(
            "CREATE TABLE IF NOT EXISTS events(run TEXT,step INTEGER,event TEXT,"
            "PRIMARY KEY(run,step))"
        )
        flow = Workflow(s, c, planner or Planner(c), None, text, db, progress)
        flow.record("start", start)
        try:
            async with asyncio.timeout_at(s.deadline), connect() as gateway:
                flow.gateway = gateway
                await flow.graph().ainvoke({"run": s}, config={"recursion_limit": 160})
        except (Exception, asyncio.CancelledError) as exc:
            s.errors.append(f"Agent interrupted ({type(exc).__name__}). Check MCP and timeout.")
            s.final = ranked(s)
            s.args = {}
            flow.record("interrupted", start, False)
    return s
