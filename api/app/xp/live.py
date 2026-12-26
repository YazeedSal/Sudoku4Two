"""XP for races and co-op games. The rules are in rules.py; this reads what they need."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.contract.xp import XpGain
from app.live.models import LiveGame, LiveSeat
from app.puzzles.models import Puzzle
from app.xp import rules, service

REASONS = {"win": "won", "forfeit_win": "won", "loss": "lost", "coop": "solved"}


def _result(mode: str, seat: LiveSeat) -> rules.LiveResult | None:
    """None for those who get nothing: who gave up, left or stayed away."""
    if mode == "coop":
        return "coop" if seat.outcome == "solved" else None
    if seat.outcome == "won":
        return "win" if seat.duration_ms is not None else "forfeit_win"
    return "loss" if seat.outcome == "lost" else None


async def _had_before(db: AsyncSession, game: LiveGame, user_id: uuid.UUID) -> bool:
    """Whether this player completed this puzzle in an earlier game."""
    earlier = (
        select(LiveSeat.game_id)
        .join(LiveGame, LiveGame.id == LiveSeat.game_id)
        .where(
            LiveSeat.user_id == user_id,
            LiveSeat.duration_ms.is_not(None),
            LiveGame.puzzle_id == game.puzzle_id,
            LiveGame.id != game.id,
        )
    )
    return await db.scalar(select(earlier.exists()))


async def _games_today(db: AsyncSession, game: LiveGame, users: list[uuid.UUID]) -> int:
    """Other games these two finished together on the UTC day this one ended."""
    a, b = aliased(LiveSeat), aliased(LiveSeat)
    day = game.ended_at.replace(hour=0, minute=0, second=0, microsecond=0)
    return await db.scalar(
        select(func.count())
        .select_from(a)
        .join(b, (b.game_id == a.game_id) & (b.user_id == users[1]))
        .join(LiveGame, LiveGame.id == a.game_id)
        .where(
            a.user_id == users[0],
            a.ended_at >= day,
            a.ended_at <= game.ended_at,
            a.game_id != game.id,
            LiveGame.status == "finished",
        )
    )


async def award_live(db: AsyncSession, game: LiveGame, seats: list[LiveSeat]) -> None:
    """Called when a game ends. Awards are added in user id order (see service.py)."""
    if game.status != "finished":
        return
    players = sorted((s for s in seats if s.user_id is not None), key=lambda s: s.user_id)
    users = [seat.user_id for seat in players]
    # Before counting, so that two games of one pair that end at once count each other.
    await service.lock_totals(db, users)
    earlier_today = await _games_today(db, game, users) if len(users) == 2 else 0
    puzzle = await db.get(Puzzle, game.puzzle_id)
    empties = [cell for cell, digit in enumerate(puzzle.clues) if digit == "0"]
    for seat in players:
        result = _result(game.mode, seat)
        if result is None:
            continue
        if game.mode == "coop":
            correct = sum(game.entered_by[cell] == seat.seat for cell in empties)
        else:
            correct = sum(seat.grid[cell] == puzzle.solution[cell] for cell in empties)
        parts = rules.live_parts(
            puzzle.difficulty,
            result,
            correct=correct,
            empties=len(empties),
            repeat=await _had_before(db, game, seat.user_id),
            earlier_today=earlier_today,
        )
        if parts:
            await service.award(
                db,
                user_id=seat.user_id,
                source_kind=game.mode,
                source_id=game.id,
                reason=REASONS[result],
                parts=parts,
                earned_at=game.ended_at,
            )


async def live_gain(db: AsyncSession, game: LiveGame, seat: LiveSeat) -> XpGain | None:
    """What this game gave the player in this seat."""
    if game.status != "finished" or seat.user_id is None:
        return None
    row = await service.find_award(db, seat.user_id, game.mode, game.id)
    return None if row is None else service.gain(row)
