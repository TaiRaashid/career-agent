"""Edit this allowlist to change the public boards queried in live mode."""

from typing import Literal

from pydantic import BaseModel, Field

from .models import Text


class Board(BaseModel, frozen=True):
    company: Text
    provider: Literal["greenhouse", "lever"]
    board: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")


BOARDS = (
    Board(company="GitLab", provider="greenhouse", board="gitlab"),
    Board(company="Zoox", provider="lever", board="zoox"),
)
