"""Quick match: a game with whoever else is looking for one. Polled, see contract/README.md."""

from typing import Annotated, Literal

from pydantic import Field

from app.contract.common import ContractModel, Difficulty, Id, RoomMode

type SearchId = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="Chosen by the page, new for every search (a UUID fits).",
    ),
]


class QuickMatchRequest(ContractModel):
    """The same request starts a search and keeps it going."""

    search_id: SearchId
    mode: RoomMode
    difficulty: Difficulty


class QuickMatchStatus(ContractModel):
    status: Literal["waiting", "matched", "stopped"]
    """stopped: this search was cancelled, or a later one (another tab) took its place."""
    game_id: Id | None
    """Set when matched: join this game. Else null."""
    elsewhere: list[Difficulty] = Field(max_length=3)
    """While waiting: other difficulties of this mode where somebody waits now."""


class CancelQuickMatchRequest(ContractModel):
    search_id: SearchId
