"""Private SQLite store. No uploaded binary or original filename is retained."""

import hashlib
import os
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "CareerAgent"
Status = Literal["unverified", "verified", "inferred"]
Source = Literal["text", "pdf", "docx", "manual"]
SECTIONS = [
    "projects",
    "experience",
    "education",
    "certifications",
    "achievements",
    "skills",
    "support",
    "resume",
]
HEADINGS = {s: s for s in SECTIONS} | {
    "professional experience": "experience",
    "work experience": "experience",
    "technical skills": "skills",
    "personal projects": "projects",
    "project": "projects",
    "awards": "achievements",
    "summary": "resume",
}


def norm(text):
    return " ".join(text.casefold().split())


def digest(text):
    return hashlib.sha256(norm(text).encode()).hexdigest()


def now():
    return datetime.now(UTC).isoformat()


class Evidence(BaseModel, frozen=True):
    id: str = Field(default_factory=lambda: uuid4().hex)
    document: str = Field(default_factory=lambda: uuid4().hex)
    source: Source = "manual"
    section: str = "support"
    original: str = Field(min_length=1, max_length=100000)
    status: Status = "unverified"
    created: str = Field(default_factory=now)
    modified: str = Field(default_factory=now)

    @property
    def normalized(self):
        return norm(self.original)

    @property
    def hash(self):
        return digest(self.original)


def sections(text, section):
    lines = []
    space = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            space = True
            continue
        label, sep, tail = line.partition(":")
        heading = HEADINGS.get(norm(label))
        boundary = bool(re.match(r"(?i)^(project|employer|company)\s*[:\-]", line))
        related = re.match(r"(?i)^(?:[-*•]|technologies:|stack:|tools:)", line)
        if heading or boundary or (space and not related):
            if lines:
                yield section, "\n".join(lines)
                lines = []
            if heading:
                section = heading
                if not sep or not tail.strip():
                    continue
                if norm(label) != "project":
                    line = tail.strip()
        space = False
        lines.append(line)
    if lines:
        yield section, "\n".join(lines)


def chunks(text, limit=600):
    """Pack complete lines or sentences, retaining the heading on continuations."""
    header = text.splitlines()[0][:120]
    current = ""
    for line in text.splitlines():
        parts = [line] if len(line) <= limit else re.split(r"(?<=[.!?])\s+", line)
        for part in parts:
            if current and len(current) + len(part) + 1 > limit:
                yield current
                current = header
            while len(current) + len(part) + 1 > limit:
                space = limit - len(current) - 1
                cut = part.rfind(" ", 0, space)
                cut = cut if cut > 0 else space
                yield (current + "\n" + part[:cut]).strip()
                current = header
                part = part[cut:].strip()
            current = (current + "\n" + part).strip()
    if current:
        yield current


class Library:
    def __init__(self, persist=False):
        if persist:
            ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(
            ROOT / "evidence.sqlite3" if persist else ":memory:", check_same_thread=False
        )
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS evidence(
          id TEXT PRIMARY KEY,document TEXT,source TEXT,section TEXT,original TEXT,
          status TEXT,created TEXT,modified TEXT,normalized TEXT,hash TEXT,
          UNIQUE(document,hash));
        CREATE TABLE IF NOT EXISTS chunks(
          id INTEGER PRIMARY KEY,eid TEXT REFERENCES evidence(id) ON DELETE CASCADE,
          body TEXT,hash TEXT,UNIQUE(eid,hash));
        CREATE VIRTUAL TABLE IF NOT EXISTS lex USING fts5(body);
        CREATE TRIGGER IF NOT EXISTS add_chunk AFTER INSERT ON chunks BEGIN
          INSERT INTO lex(rowid,body) VALUES(new.id,new.body);
        END;
        CREATE TRIGGER IF NOT EXISTS drop_chunk AFTER DELETE ON chunks BEGIN
          DELETE FROM lex WHERE rowid=old.id;
        END;
        CREATE TABLE IF NOT EXISTS vectors(
          hash TEXT,version TEXT,data BLOB,PRIMARY KEY(hash,version));
        """)

    def records(self):
        return [
            Evidence.model_validate(dict(row))
            for row in self.db.execute("SELECT * FROM evidence ORDER BY rowid")
        ]

    def _index(self, e):
        self.db.executemany(
            "INSERT OR IGNORE INTO chunks(eid,body,hash) VALUES(?,?,?)",
            [(e.id, body, digest(body)) for body in chunks(e.original)],
        )

    def _prune(self):
        self.db.execute("DELETE FROM vectors WHERE hash NOT IN (SELECT hash FROM chunks)")
        self.db.execute("INSERT INTO lex(lex) VALUES('optimize')")

    def put(self, e):
        with self.db:
            self._write(e)
            self._prune()

    def _write(self, e):
        if not e.normalized or e.section not in SECTIONS:
            raise ValueError("Check evidence text and section.")
        self.db.execute(
            """INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET original=excluded.original,
                normalized=excluded.normalized,hash=excluded.hash,status=excluded.status,
                section=excluded.section,modified=excluded.modified""",
            (
                e.id,
                e.document,
                e.source,
                e.section,
                e.original,
                e.status,
                e.created,
                now(),
                e.normalized,
                e.hash,
            ),
        )
        self.db.execute("DELETE FROM chunks WHERE eid=?", (e.id,))
        self._index(e)

    def ingest(self, text, source="text", section="resume"):
        if (
            not text.strip()
            or len(text) > 100000
            or source not in ("text", "pdf", "docx", "manual")
        ):
            raise ValueError("Check input")
        document = uuid4().hex
        known = {row[0] for row in self.db.execute("SELECT hash FROM evidence")}
        added = []
        with self.db:
            for name, original in sections(text, section):
                if digest(original) not in known:
                    e = Evidence(
                        document=document, original=original, section=name, source=source
                    )
                    self._write(e)
                    added.append(e.id)
                    known.add(e.hash)
        return added

    def remove(self, eid=None, document=None):
        with self.db:
            if eid:
                self.db.execute("DELETE FROM evidence WHERE id=?", (eid,))
            elif document:
                self.db.execute("DELETE FROM evidence WHERE document=?", (document,))
            else:
                raise ValueError("Choose an evidence or document ID")
            self._prune()

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM evidence")
            self._prune()
        self.db.execute("VACUUM")

    def reindex(self):
        with self.db:
            self.db.execute("DELETE FROM chunks")
            for record in self.records():
                self._index(record)
            self._prune()
