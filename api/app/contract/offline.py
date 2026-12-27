"""Solo levels played without a connection: downloading them, and sending in the results."""

from typing import Annotated

from pydantic import Field

from app.contract.common import ContractModel, Difficulty, Grid, Id
from app.contract.xp import XpGain

OFFLINE_DOWNLOAD_MAX = 20
"""Levels in one download."""

type ResultId = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        description="A UUID the device chooses once per solved game, the same however often "
        "it is sent.",
    ),
]


class OfflineDownloadRequest(ContractModel):
    difficulty: Difficulty
    count: int = Field(strict=True, ge=1, le=OFFLINE_DOWNLOAD_MAX)
    exclude: list[Id] = Field(max_length=200)
    """Levels the device holds already."""


class OfflineLevel(ContractModel):
    ticket: Id
    """Says that the server gave this level to this player. Sent back with the result."""
    level_id: Id
    difficulty: Difficulty
    number: int = Field(strict=True, ge=1)
    puzzle: Grid
    """The givens only. The solution is never sent."""


class OfflineLevels(ContractModel):
    levels: list[OfflineLevel]
    """The lowest numbered ones not solved and not excluded. May be fewer than asked, or none."""


class OfflineResultRequest(ContractModel):
    ticket: Id
    """Of the downloaded level. Another player's ticket is refused: a result waiting on a
    device that changed hands never counts for the wrong person."""
    result_id: ResultId
    grid: Grid
    """The finished grid."""


class OfflineResult(ContractModel):
    result_id: ResultId
    game_id: Id
    xp: XpGain
