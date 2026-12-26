"""Bootstrap once. SQLite owns subsequent changes."""

import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .models import Text

Provider = Literal["greenhouse", "lever", "ashby", "smartrecruiters"]


class Board(BaseModel, frozen=True):
    company: Text
    provider: Provider
    board: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")

    @property
    def key(self):
        return f"{self.provider}:{self.board}"


SEEDS = {}
with Path(__file__).with_name("boards.csv").open(encoding="utf8") as stream:
    for row in csv.DictReader(stream):
        board = Board.model_validate(row)
        SEEDS.setdefault(board.provider, {})[board.board] = board.company
FEEDS = ("himalayas", "remotive", "jooble", "adzuna", "jobicy", "wwr", "arbeitnow")
