"""Bounded read-only LangGraph. Checkpoints deliberately omit working memory."""

import asyncio
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field
from time import monotonic
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from . import agent_tools
from .geography import names
from .intent import SearchIntent, normal, ranked
from .local_model import Action, Planner, Settings
from .matching import Match, Results
from .models import Job, SearchResults
from .planning import PublicPlanner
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
    intent: SearchIntent | None = None
    reasons: list[str] = field(default_factory=list)
    passes: list[dict] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)
    attempts: list[dict] = field(default_factory=list)
    elapsed: float = 0

    strategy: list[Action] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    retrieved: set[str] = field(default_factory=set)
    evaluated: set[str] = field(default_factory=set)
    shortlist: dict[str, Match] = field(default_factory=dict)
    adjustments: dict = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    final: list[Match] = field(default_factory=list)
    fallback: bool = False
    tool: str = ""
    args: dict = field(default_factory=dict)
    calls: int = 0
    valid_actions: int = 0

    def issue(self, reason):
        if reason not in self.reasons:
            self.reasons.append(reason)


class State(TypedDict):
    run: Run
    route: str


def equivalent(action):
    return tuple(sorted(set(re.findall("[a-z0-9+#]+", normal(action.query)))))


class Workflow:
    memory = None

    def recommendations(self, s):
        if self.memory is None:
            return ranked(s)
        from .recommend import rank

        picks = rank(s.shortlist.values(), self.memory)[:10]
        s.adjustments = {p.match.job.job_id: (p.reasons, p.note) for p in picks}
        return [p.match for p in picks]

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
        self.remaining = config.candidates
        self.offset = None
        self.plan = []
        self.broad = False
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
            reasons=s.reasons.copy(),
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
        else:
            self.next = "interpret_intent"

    def interpret_intent(self, s):
        try:
            intent = s.intent or SearchIntent.parse(s.goal)
            if intent.level == "intern" and s.profile.internship_available is False:
                raise ValueError("Check internship availability in your reviewed profile.")
            if intent.level not in ("any", s.profile.level) and s.profile.level != "any":
                raise ValueError("Goal conflicts with selected experience level.")
            places = set()
            for place in s.profile.locations:
                if not names(place):
                    raise ValueError("Check candidate location preferences.")
                places.update(names(place) - {"india"})
            requested = names(" ".join(intent.locations))
            if places and requested and not places.intersection(requested):
                raise ValueError("Goal conflicts with candidate locations.")
            if places and places <= names(" ".join(intent.excluded_locations)):
                raise ValueError("All candidate locations were excluded.")
            s.intent = intent.model_copy(
                update={
                    "locations": sorted(places.intersection(requested) or places or requested),
                    "level": s.profile.level if intent.level == "any" else intent.level,
                }
            )
        except ValueError as exc:
            s.issue("intent interpretation failure")
            s.errors.append(str(exc) if type(exc) is ValueError else "Review search filters.")
            return
        s.profile = s.profile.model_copy(
            update={
                "locations": ["India"],
                "level": s.intent.level,
                "roles": s.profile.roles or (s.intent.roles + s.intent.aliases)[:6],
            }
        )
        self.request("get_source_status")

    async def decide(self, s):
        if not s.models:
            s.issue("exhausted execution budget")
            return None
        if not s.calls and not await self.planner.healthy():
            s.issue("model unavailable")
            return None
        hybrid = self.config.method == "hybrid"
        for method in ["schema", "native"] if hybrid else [self.config.method]:
            if not s.models:
                s.issue("exhausted execution budget")
                break
            s.models -= 1
            s.calls += 1
            feedback = dict(
                previous=[
                    {**p, "queries": [q[:36] for q in p["queries"][:5]]} for p in s.passes[-3:]
                ],
                excluded=dict(Counter(s.excluded.values())),
                remaining=dict(
                    tools=s.tools,
                    models=s.models,
                    candidates=self.remaining,
                    seconds=int(s.deadline - monotonic()),
                ),
            )
            public = isinstance(self.planner, PublicPlanner)
            attempt = {
                "method": self.planner.model if public else method,
                "tokens": None,
                "action": None,
            }
            s.attempts.append(attempt)
            start = monotonic()
            try:
                args = (
                    s.goal,
                    feedback if public or isinstance(self.planner, Planner) else s.strategy,
                    len(s.shortlist),
                )
                kwargs = (
                    {"native": method == "native"} if isinstance(self.planner, Planner) else {}
                )
                raw, attempt["tokens"] = await self.planner.choose(*args, **kwargs)
                action = Action.model_validate(raw)
                s.valid_actions += 1
                attempt["action"] = action
                if (
                    action.tool == "match_jobs"
                    and self.broad
                    or action.tool == "search_jobs"
                    and any(
                        a.tool == action.tool and equivalent(a) == equivalent(action)
                        for a in s.strategy
                    )
                ):
                    s.issue("repeated action")
                    continue
                return action
            except TimeoutError:
                s.issue("model timeout")
            except (ValueError, TypeError):
                s.issue("invalid structured action")
            except Exception:
                s.issue("model unavailable")
                if public and self.planner.warning:
                    s.errors.append("Cloud planner: " + self.planner.warning)
            finally:
                attempt["ms"] = round(1000 * (monotonic() - start))
        return None

    async def strategy(self, s):
        previous = len(s.attempts)
        action = await self.decide(s)
        if action is None:
            s.errors.append("Planner recovery: " + s.reasons[-1])
            s.fallback = True
            if self.memory and not s.passes and s.tools >= 2 and s.intent.level == "intern":
                self.plan = list(
                    dict.fromkeys([*s.intent.terms()[:10], "intern", "internship"])
                )
                self.search(0)
            else:
                self.match(s.profile)
        else:
            s.strategy.append(action)
            if action.tool == "search_jobs" and s.tools >= 2 and self.remaining:
                seed = action.query
                terms = s.intent.terms()
                if any(normal(t) in normal(seed) for t in terms) or not terms or s.passes:
                    extras = terms
                    if s.intent.level == "intern":
                        extras = extras + ["intern", "internship"]
                    if s.passes or len(seed.split()) > 1:
                        extras = extras + [
                            t
                            for t in seed.split()
                            if len(t) > 2
                            and t.lower()
                            not in {"and", "for", "with", "open", "the", "jobs", "roles"}
                        ]
                    phrases = [seed, *extras]
                else:
                    phrases = [seed]
                if isinstance(self.planner, PublicPlanner):
                    phrases = [seed, *self.planner.extra, *phrases]
                self.plan = list(dict.fromkeys(x.lower() for x in phrases))[:12]
                self.search(0)
            else:
                if action.tool == "search_jobs":
                    s.issue("exhausted execution budget")
                    s.fallback = True
                self.match(s.profile)
        return sum(a["tokens"] or 0 for a in s.attempts[previous:]) or None

    def search(self, offset):
        self.request(
            "search_jobs",
            mode="indexed",
            alternatives=self.plan,
            limit=min(self.config.page_size, self.remaining),
            offset=offset,
        )

    def match(self, profile, **kwargs):
        if not kwargs:
            self.broad = True
            self.offset = None
        self.request(
            "match_jobs",
            profile=profile.model_dump(mode="json"),
            limit=min(50, max(1, self.remaining)) if not kwargs else len(kwargs["job_ids"]),
            **kwargs,
        )

    def select_tool(self, s):
        if s.tools:
            self.next = "validate_arguments"
        else:
            s.issue("exhausted execution budget")

    def validate_arguments(self, s):
        self.gateway.validate(s.tool, s.args, s.retrieved, self.text)
        signature = (s.tool, json.dumps(s.args, sort_keys=True))
        if signature in self.seen:
            s.issue("repeated action")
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
                if self.config.deterministic:
                    self.match(s.profile)
                else:
                    self.next = "strategy"
            else:
                s.issue("empty retrieval")
                s.errors.append("Index empty. Run career-ingest separately.")
        elif s.tool == "search_jobs":
            page = SearchResults.model_validate(data)
            self.offset = page.next_offset
            self.page = [
                j.job_id
                for j in page.jobs
                if j.source != "sample" and j.job_id not in s.retrieved
            ]
            self.remaining -= len(self.page)
            s.passes.append(
                dict(
                    queries=self.plan,
                    offset=s.args["offset"],
                    returned=len(page.jobs),
                    eligible=0,
                )
            )
            s.retrieved.update(self.page)
            if self.page:
                self.match(s.profile, job_ids=self.page)
            else:
                if not page.jobs:
                    s.issue("empty retrieval")
                    if len(self.plan) == 1 and len(self.plan[0].split()) > 1:
                        s.issue("excessively restrictive query")
                self.next = "evaluate_coverage"
        elif s.tool == "match_jobs":
            result = Results.model_validate(data)
            s.coverage["evaluations"] = s.coverage.get("evaluations", 0) + result.evaluated
            pool = s.args.get("job_ids", [])
            if not pool:
                s.passes.append(
                    dict(queries=["profile"], returned=len(result.matches), eligible=0)
                )
                self.remaining -= len(result.matches)
            for key in pool:
                s.evaluated.add(key)
                s.excluded[key] = "profile or eligibility"
            for m in result.matches:
                key = m.job.job_id
                if pool and key not in pool:
                    raise ValueError("Unexpected ID")
                s.retrieved.add(key)
                s.evaluated.add(key)
                reason = s.intent.reject(m) or (self.memory and self.memory.reject(m))
                if reason:
                    s.excluded[key] = reason
                else:
                    s.excluded.pop(key, None)
                    s.shortlist[key] = m
                    s.passes[-1]["eligible"] += 1
            self.next = "evaluate_coverage"
        else:
            job = Job.model_validate(data)
            if job.job_id != s.args["job_id"]:
                raise ValueError("Detail mismatch")
            self.next = "recommend"

    def evaluate_coverage(self, s):
        s.coverage["eligible"] = len(s.shortlist)
        if not s.shortlist and s.passes[-1]["returned"]:
            s.issue("no eligible matches")
        if (
            self.offset is not None
            and self.remaining
            and s.tools >= 2
            and len(s.shortlist) < 10
        ):
            self.search(self.offset)
        elif (
            len(s.shortlist) < 3
            and s.refinements
            and s.tools
            and self.remaining
            and not s.fallback
            and not self.config.deterministic
        ):
            self.next = "refine"
        elif not s.shortlist and s.tools and self.remaining and not self.broad:
            s.fallback = True
            self.match(s.profile)
        elif s.shortlist and s.tools:
            self.request(
                "get_job_details", mode="indexed", job_id=self.recommendations(s)[0].job.job_id
            )
        else:
            if not s.shortlist and (not s.tools or not self.remaining):
                s.issue("exhausted execution budget")
            self.next = "recommend"

    def refine(self, s):
        s.refinements -= 1
        self.next = "strategy"

    def recommend(self, s):
        s.final = self.recommendations(s)

    def finish(self, s):
        s.args = {}
        s.final = self.recommendations(s)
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
                    if name == "validate_arguments":
                        self.s.issue("invalid tool arguments")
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
    intent: SearchIntent | None = None,
    text=None,
    config=None,
    planner=None,
    connect=agent_tools.session,
    memory=None,
    progress=lambda event: None,
):
    c = config or Settings()
    start = monotonic()
    s = Run(goal, profile, c.models, c.tools, c.refinements, start + c.seconds)
    s.intent = intent
    with closing(sqlite3.connect(c.history)) as db, tracing_context(enabled=False):
        db.execute(
            "CREATE TABLE IF NOT EXISTS events(run TEXT,step INTEGER,event TEXT,"
            "PRIMARY KEY(run,step))"
        )
        flow = Workflow(s, c, planner or Planner(c), None, text, db, progress)
        flow.memory = memory
        flow.record("start", start)
        try:
            async with asyncio.timeout_at(s.deadline), connect() as gateway:
                flow.gateway = gateway
                await flow.graph().ainvoke({"run": s}, config={"recursion_limit": 160})
        except (Exception, asyncio.CancelledError) as exc:
            if isinstance(exc, TimeoutError):
                s.issue("exhausted execution budget")
            s.errors.append(f"Agent interrupted ({type(exc).__name__}). Check MCP and timeout.")
            s.final = flow.recommendations(s)
            s.args = {}
            flow.record("interrupted", start, False)
    s.elapsed = monotonic() - start
    return s
