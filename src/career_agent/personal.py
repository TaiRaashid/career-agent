"""Local journal. One opt-in database, no resume, posting body or draft columns."""

import csv
import io
import json
import sqlite3
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .evidence import ROOT
from .models import JobSummary, Text
from .storage import identity, now

STATES = (
    "Discovered",
    "Saved",
    "Preparing",
    "Ready to apply",
    "Applied",
    "Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
    "Archived",
)
POSITIVE = ("Interested", "Saved", "Applied")
ACTIONS = (
    *POSITIVE,
    "Dismissed",
    "Wrong location",
    "Too senior",
    "Wrong role",
    "Irrelevant skills",
    "Duplicate",
    "Expired",
    "Other reason",
)


class Preferences(BaseModel, extra="forbid"):
    roles: list[Text] = []
    aliases: list[Text] = []
    preferred: list[Text] = []
    required: list[Text] = []
    excluded: list[Text] = []
    locations: list[Text] = []
    excluded_locations: list[Text] = []
    require_location: bool = False
    remote: Literal["any", "prefer", "require", "exclude"] = "any"
    hybrid: Literal["any", "prefer", "exclude"] = "any"
    internships: Literal["any", "prefer", "require", "exclude"] = "any"
    level: Literal["any", "entry", "experienced"] = "any"
    graduation_year: int | None = Field(None, ge=1950, le=2100)
    availability: date | None = None
    company_traits: list[Text] = []
    compensation: Text | None = None
    industries: list[Text] = []
    freshness_days: int | None = Field(None, ge=1, le=3650)
    require_fresh: bool = False

    @model_validator(mode="after")
    def constraints(self):
        if self.require_fresh and not self.freshness_days:
            raise ValueError("A required posting window needs freshness days")
        if self.require_location and not self.locations:
            raise ValueError("A required location needs at least one location")
        if {t.casefold() for t in self.required} & {t.casefold() for t in self.excluded}:
            raise ValueError("A required technology cannot also be excluded")
        return self


class Journal:
    def __init__(self, path=None):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS events(
        seq INTEGER PRIMARY KEY, at TEXT, id TEXT, link TEXT, snapshot TEXT,
        action TEXT, stage TEXT, notes TEXT, deadline TEXT, followup TEXT,
        features TEXT, undone INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS by_job ON events(id,undone,seq);
        CREATE INDEX IF NOT EXISTS by_link ON events(link,undone);
        """)

    @classmethod
    def local(cls):
        return cls(ROOT / "personal.sqlite3")

    def get(self, key):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))

    def preferences(self):
        return Preferences.model_validate_json(self.get("preferences") or "{}")

    def save(self, prefs):
        self.set("preferences", prefs.model_dump_json())

    def events(self):
        return [
            dict(r)
            for r in self.db.execute("SELECT * FROM events WHERE NOT undone ORDER BY seq DESC")
        ]

    def current(self, field="stage"):
        latest = {}
        for row in self.events():
            if row[field]:
                latest.setdefault(row["id"], row)
        return latest

    def record(
        self,
        job,
        *,
        action=None,
        stage=None,
        notes="",
        deadline: date | None = None,
        followup: date | None = None,
        confirmed=False,
        keep_applied=False,
        skills=(),
    ):
        if (
            (action is not None and action not in ACTIONS)
            or (stage is not None and stage not in STATES)
            or not (action or stage)
        ):
            raise ValueError("Choose a feedback action or application stage")
        if keep_applied:
            if stage != "Applied" or action:
                raise ValueError("Invalid application edit")
        elif action == "Applied" or stage == "Applied":
            if not confirmed:
                raise ValueError("Confirm that you already applied")
            action = stage = "Applied"
        snapshot = JobSummary.model_validate(job.model_dump())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if keep_applied and self.current().get(job.job_id, {}).get("stage") != "Applied":
                raise ValueError("Review the current status first")
            if (
                action == "Applied"
                and self.db.execute(
                    "SELECT 1 FROM events WHERE NOT undone AND stage='Applied' "
                    "AND (id=? OR link=?)",
                    (job.job_id, identity(job)),
                ).fetchone()
            ):
                raise ValueError(
                    "Already marked applied. Undo the earlier entry to correct it."
                )
            self.db.execute(
                """INSERT INTO events
                (at,id,link,snapshot,action,stage,notes,deadline,followup,features)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    now(),
                    job.job_id,
                    identity(job),
                    snapshot.model_dump_json(),
                    action,
                    stage,
                    notes,
                    deadline and deadline.isoformat(),
                    followup and followup.isoformat(),
                    json.dumps(list(skills or job.skills or ())),
                ),
            )

    def undo(self, seq):
        with self.db:
            self.db.execute("UPDATE events SET undone=1 WHERE seq=?", (seq,))

    def forget_feedback(self):
        with self.db:
            self.db.execute("DELETE FROM events WHERE stage IS NULL")
            self.db.execute("UPDATE events SET action=NULL,features='[]'")

    def erase(self):
        with self.db:
            self.db.execute("DELETE FROM events")
            self.db.execute("DELETE FROM settings")

    def export(self):
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
        writer.writerow(
            ["id", "employer", "title", "url", "stage", "deadline", "followup", "notes", "at"]
        )
        for row in self.current().values():
            j = JobSummary.model_validate_json(row["snapshot"])
            fields = [
                j.job_id,
                j.company,
                j.title,
                j.application_url or j.source_url,
                *(row[k] for k in ("stage", "deadline", "followup", "notes", "at")),
            ]
            writer.writerow(safe_cell(str(v or "")) for v in fields)
        return buf.getvalue()


def safe_cell(value):
    if value.lstrip("\ufeff \n\r\t\v\f").startswith(("=", "+", "-", "@")) or value.startswith(
        ("\t", "\r", "\n")
    ):
        return "'" + value
    return value
