"""Configurable local model, curated cloud inventory and typed inference contracts."""

from typing import Literal

from pydantic import BaseModel, Field

from .local import local_model

LOCAL = local_model()
GROQ = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")
GOOGLE = (
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemma-4-31b-it",
    "gemma-4-26b-a4b-it",
    "gemini-3.8-flash",
)
if LOCAL in (*GROQ, *GOOGLE):
    raise ValueError("CAREER_AGENT_MODEL conflicts with a cloud ID. Use a local alias.")
CLOUD_CHOICES = (GROQ[2], GROQ[0], GROQ[1], GOOGLE[1], GOOGLE[0])
MODELS = {
    LOCAL: "ollama",
    **dict.fromkeys(GROQ, "groq"),
    **dict.fromkeys(GOOGLE, "google"),
    "mock": "mock",
    "rules": "rules",
}
LIMITS = {
    **dict.fromkeys(GROQ, (10, 100, 8000, 200000)),
    **dict.fromkeys(GOOGLE[:2], (15, 500, 250000, 0)),
    **dict.fromkeys(GOOGLE[2:4], (30, 14400, 16000, 0)),
    GOOGLE[-1]: (5, 20, 250000, 0),
}
Mode = Literal["LOCAL_ONLY", "CLOUD_PUBLIC", "CLOUD_APPROVED"]
Task = Literal[
    "intent",
    "requirements",
    "skill",
    "bullet",
    "answer",
    "plan",
    "adversarial",
    "strategy",
    "extract",
    "assess",
    "rerank",
]

Kind = Literal[
    "skill",
    "experience",
    "education",
    "graduation",
    "location",
    "remote",
    "student",
    "employment",
    "salary",
    "responsibility",
    "ambiguous",
]
Priority = Literal["mandatory", "preferred", "unspecified"]
Relation = Literal["direct", "transferable", "partial", "missing", "contradicted", "review"]


class Strategy(BaseModel, extra="forbid"):
    tool: Literal["search_jobs", "match_jobs"]
    queries: list[str]


class Passage(BaseModel, extra="forbid"):
    line: int
    kind: Kind
    priority: Priority


class Extraction(BaseModel, extra="forbid"):
    items: list[Passage]


class Judgment(BaseModel, extra="forbid"):
    line: int
    relation: Relation
    evidence: list[int]
    focus: Literal["design", "debugging", "testing", "tradeoffs", "clarify"]


class Assessment(BaseModel, extra="forbid"):
    items: list[Judgment]


class Intent(BaseModel, extra="forbid"):
    required: list[str]
    alternatives: list[str]
    preferred: list[str]
    excluded: list[str]
    location: str
    internship: bool
    remote: bool
    student: bool


class Requirements(BaseModel, extra="forbid"):
    required: list[str]
    preferred: list[str]
    years: int
    location: str
    graduation: str


class Skill(BaseModel, extra="forbid"):
    relation: Literal["direct", "transferable", "unknown", "contradicted"]


class Draft(BaseModel, extra="forbid"):
    text: str
    citations: list[str]
    abstain: bool


class Plan(BaseModel, extra="forbid"):
    tool: Literal[
        "search_jobs", "match_jobs", "get_job_details", "get_source_status", "abstain"
    ]
    argument: str


class Ordering(BaseModel, extra="forbid"):
    order: list[int]


SCHEMAS = {
    "rerank": Ordering,
    "strategy": Strategy,
    "extract": Extraction,
    "assess": Assessment,
    "intent": Intent,
    "requirements": Requirements,
    "skill": Skill,
    "bullet": Draft,
    "answer": Draft,
    "plan": Plan,
    "adversarial": Draft,
}


class Message(BaseModel, frozen=True):
    role: Literal["system", "user"]
    content: str = Field(min_length=1, max_length=4000, repr=False)


class Request(BaseModel, frozen=True, extra="forbid"):
    model: str
    task: Task
    messages: tuple[Message, ...] = Field(min_length=1, max_length=4, repr=False)
    privacy: Literal["synthetic", "public", "private", "redacted"] = "private"
    temperature: float = Field(default=0.1, ge=0, le=1)
    output: int = Field(default=512, ge=32, le=1024)
    timeout: float = Field(default=60, gt=0, le=120)

    @property
    def schema_type(self):
        return SCHEMAS[self.task]


class Result(BaseModel):
    provider: str
    requested: str
    actual: str | None = None
    task: Task
    input_tokens: int | None = None
    output_tokens: int | None = None
    seconds: float = 0
    finish: str = ""
    json_valid: bool = False
    valid: bool = False
    retries: int = 0
    fallback: str | None = None
    error: str = ""
    value: BaseModel | None = Field(default=None, exclude=True, repr=False)
