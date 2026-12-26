"""Puzzles that belong to a tournament that is upcoming or running: rooms must not use them."""

from sqlalchemy import ColumnElement, select

from app.game import clock
from app.puzzles.models import Puzzle
from app.tournaments.models import TournamentPuzzle, TournamentRow


def not_reserved() -> ColumnElement[bool]:
    """A condition on Puzzle."""
    reserved = (
        select(TournamentPuzzle.puzzle_id)
        .join(TournamentRow, TournamentRow.id == TournamentPuzzle.tournament_id)
        .where(TournamentRow.cancelled_at.is_(None), TournamentRow.ends_at > clock.now())
    )
    return Puzzle.id.not_in(reserved)
