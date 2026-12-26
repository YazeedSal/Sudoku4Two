"""What a finished game earned."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import ContractModel, Count

type PlayerLevel = Annotated[int, Field(strict=True, ge=1)]


class XpPart(ContractModel):
    kind: Literal[
        "solved",
        "repeat",
        "no_mistakes",
        "speed",
        "won",
        "raced",
        "forfeit",
        "coop",
        "same_partner",
        "place",
    ]
    """repeat replaces the rest for a puzzle completed before. Races: solved and won, raced
    (lost) or forfeit (won because the other stopped). coop: a shared grid. same_partner
    replaces the rest after many games with one person in a day.
    place: a high place in a tournament."""
    xp: Count


class XpGain(ContractModel):
    amount: Count
    parts: list[XpPart]
    """They add up to amount."""
    level_before: PlayerLevel
    level_after: PlayerLevel

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.amount != sum(part.xp for part in self.parts):
            raise ValueError("the parts must add up to the amount")
        if self.level_after < self.level_before:
            raise ValueError("a gain cannot lower the level")
        return self
