"""Conservative local extraction. No network access or disk writes."""

import re
from io import BytesIO
from typing import Literal
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from pydantic import BaseModel, Field
from pypdf import PdfReader

from .models import Text

Level = Literal["intern", "entry", "experienced", "any"]
SKILLS = {
    "Python": "python",
    "Java": "java",
    "JavaScript": "javascript|js",
    "TypeScript": "typescript",
    "Go": r"golang|Go programming|(?-i:Go)(?=,|$|/)",
    "Rust": "rust",
    "C++": r"c\+\+",
    "SQL": "sql",
    "PostgreSQL": "postgres(?:ql)?",
    "MySQL": "mysql",
    "SQLite": "sqlite",
    "Redis": "redis",
    "React": r"react(?:\.js)?",
    "Node.js": r"node\.?js",
    "FastAPI": "fastapi",
    "Django": "django",
    "Spring Boot": "spring boot",
    "REST": "rest(?:ful)?(?: apis?)?",
    "Git": "git",
    "Docker": "docker",
    "Kubernetes": "kubernetes|k8s",
    "AWS": "aws|amazon web services",
    "Linux": "linux",
    "Pytest": "pytest",
    "Kafka": "kafka",
    "Pandas": "pandas",
    "AI": "ai|artificial intelligence",
    "LLM": "llms?|large language models?",
    "Machine learning": "machine learning",
    "MCP": "mcp|model context protocol",
    "CI/CD": "ci/cd",
    "Microservices": "microservices?",
    "Flask": "flask",
}
PATTERNS = {
    k: re.compile(r"(?<![\w+])(?:" + v + r")(?![\w+])", re.I) for k, v in SKILLS.items()
}
HEADINGS = {
    "experience": "experience",
    "work experience": "experience",
    "internships": "experience",
    "professional experience": "experience",
    "projects": "projects",
    "personal projects": "projects",
    "education": "qualifications",
    "qualifications": "qualifications",
    "certifications": "qualifications",
    "target roles": "roles",
    "target role": "roles",
    "preferred roles": "roles",
    "preferred locations": "locations",
    "preferred location": "locations",
    "skills": "skills",
    "technical skills": "skills",
    "summary": "summary",
    "interests": "ignore",
    "objective": "ignore",
    "references": "ignore",
    "desired skills": "ignore",
    "learning goals": "ignore",
}


class Profile(BaseModel, extra="forbid"):
    skills: list[Text] = Field(default_factory=list, max_length=60)
    projects: list[Text] = Field(default_factory=list, max_length=30)
    experience: list[Text] = Field(default_factory=list, max_length=30)
    qualifications: list[Text] = Field(default_factory=list, max_length=30)
    roles: list[Text] = Field(default_factory=list, max_length=6)
    locations: list[Text] = Field(default_factory=list, max_length=8)
    level: Level = "any"
    years: float | None = Field(default=None, ge=0, le=80)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    recommendations: list[str] = Field(default_factory=list)


def skills(text):
    return [k for k, pattern in PATTERNS.items() if pattern.search(text)]


def read_upload(name: str, content: bytes):
    if not 0 < len(content) <= 5_000_000:
        raise ValueError("Upload a non-empty file up to 5 MB.")
    try:
        if name.lower().endswith(".pdf") and content.startswith(b"%PDF"):
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted or len(reader.pages) > 20:
                raise ValueError
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        elif name.lower().endswith(".docx"):
            with ZipFile(BytesIO(content)) as zip_file:
                info = zip_file.getinfo("word/document.xml")
                if info.file_size > 5_000_000:
                    raise ValueError
                document = fromstring(zip_file.read(info), forbid_dtd=True)
                text = "\n".join(
                    "".join(n.text or "" for n in p.iterfind(".//{*}t"))
                    for p in document.iterfind(".//{*}p")
                )
        else:
            raise ValueError
    except Exception:
        raise ValueError(
            "Use an unencrypted, text-based PDF (up to 20 pages) or DOCX."
        ) from None
    if not text.strip():
        raise ValueError("No readable text. Paste the text instead.")
    return text


def parse(text: str, roles=None, locations=None, level: Level = "any", years=None):
    if not text.strip() or len(text) > 100000:
        raise ValueError("Provide 1-100,000 characters of resume text.")
    fields = {k: [] for k in set(HEADINGS.values())}
    section = "summary"
    for line in text.splitlines():
        line = re.sub(r"https?://\S+", "", line)
        line = line.strip(" \t-*\u2022")
        heading, _, tail = line.partition(":")
        heading = heading.strip()
        if heading.lower() in HEADINGS:
            section = HEADINGS[heading.lower()]
            line = tail.strip()
        if not line or section == "ignore" or re.search(r"@|https?://|\+?\d[\d -]{8,}\d", line):
            continue
        if section in ("roles", "locations"):
            fields[section].extend(x.strip() for x in line.split(",") if x.strip())
        else:
            fields[section].append(line[:200])
    unsupported = re.compile(
        r"\b(no|not|without|aspiring|want to|plan to|interested in|"
        r"unfamiliar|learning to|seeking|aiming for)\b",
        re.I,
    )
    evidence = [
        s
        for key in ("summary", "experience", "projects", "skills", "qualifications")
        for s in re.split(r"[,;]", " ; ".join(fields[key]))
        if not unsupported.search(s)
    ]
    found = skills("\n".join(evidence))
    edu = "\n".join(fields["qualifications"])
    graduation = re.search(
        r"(?:expected(?: graduation)?|graduation|graduating|class of)\D{0,16}(20\d\d)",
        edu,
        re.I,
    )
    years_match = re.search(
        r"\b(\d{1,2})\+? years? of (?:professional |software )?experience\b",
        "\n".join(
            s for s in fields["summary"] + fields["experience"] if not unsupported.search(s)
        ),
        re.I,
    )
    suggestions = []
    if (
        not roles
        and not fields["roles"]
        and set(found) & {"REST", "FastAPI", "Django", "Spring Boot"}
    ):
        suggestions.append("Consider backend development based on API/framework mentions.")
    return Profile(
        skills=found,
        projects=fields["projects"][:30],
        experience=fields["experience"][:30],
        qualifications=fields["qualifications"][:30],
        roles=roles or fields["roles"][:6],
        locations=locations or fields["locations"][:8],
        level=level,
        years=years if years is not None else int(years_match[1]) if years_match else None,
        graduation_year=int(graduation[1]) if graduation else None,
        recommendations=suggestions,
    )
