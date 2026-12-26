"""Storing the results of an ended tournament, once, and reviewing flagged ones."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.game import clock
from app.identity.models import User
from app.puzzles.models import Puzzle
from app.tournaments import rules
from app.tournaments.models import TournamentEntry, TournamentRow, TournamentSolve
from app.xp import rules as xp_rules
from app.xp import service as xp


async def due(db: AsyncSession) -> list[uuid.UUID]:
    return list(
        await db.scalars(
            select(TournamentRow.id)
            .where(
                TournamentRow.finalized_at.is_(None),
                TournamentRow.cancelled_at.is_(None),
                TournamentRow.ends_at <= clock.now() - rules.FINALIZE_DELAY,
            )
            .order_by(TournamentRow.ends_at)
        )
    )


async def _locked(db: AsyncSession, tournament_id: uuid.UUID) -> TournamentRow | None:
    """Waits for every move that is being made, and keeps new ones out."""
    return await db.scalar(
        select(TournamentRow)
        .where(TournamentRow.id == tournament_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def _entries(db: AsyncSession, tournament_id: uuid.UUID) -> list[TournamentEntry]:
    """In the order of their user ids, which is the order XP must be awarded in."""
    return list(
        await db.scalars(
            select(TournamentEntry)
            .where(TournamentEntry.tournament_id == tournament_id)
            .order_by(TournamentEntry.user_id, TournamentEntry.id)
        )
    )


def _set_places(entries: list[TournamentEntry]) -> list[TournamentEntry]:
    """Returns the counted ones."""
    counted = [e for e in entries if e.review not in ("pending", "rejected")]
    for entry in entries:
        entry.final_place = None
    places = rules.places([(e.solved_count, e.last_solve_ms) for e in counted])
    for entry, place in zip(counted, places, strict=True):
        entry.final_place = place
    return counted


async def _participants(db: AsyncSession, counted: list[TournamentEntry]) -> int:
    """Accounts that solved something: guests cost nothing to make."""
    ids = [e.user_id for e in counted if e.user_id and e.solved_count]
    accounts = await db.scalars(select(User.id).where(User.id.in_(ids), User.username.is_not(None)))
    return len(accounts.all())


async def _award(db: AsyncSession, entry: TournamentEntry, participants: int) -> None:
    if entry.user_id is None or not entry.solved_count:
        return
    other_solve = aliased(TournamentSolve)
    other_entry = aliased(TournamentEntry)
    # Solved by this player before, in any tournament: also in one that ran at the same time.
    before = (
        select(other_solve.entry_id)
        .join(other_entry, other_entry.id == other_solve.entry_id)
        .where(
            other_entry.user_id == entry.user_id,
            other_solve.entry_id != TournamentSolve.entry_id,
            other_solve.puzzle_id == TournamentSolve.puzzle_id,
            other_solve.skipped.is_(False),
            other_solve.ended_at < TournamentSolve.ended_at,
        )
        .exists()
    )
    rows = (
        await db.execute(
            select(Puzzle.difficulty, before.label("repeat"), TournamentSolve.ended_at)
            .join(Puzzle, Puzzle.id == TournamentSolve.puzzle_id)
            .where(TournamentSolve.entry_id == entry.id, TournamentSolve.skipped.is_(False))
        )
    ).all()
    await xp.award(
        db,
        user_id=entry.user_id,
        source_kind=xp.TOURNAMENT,
        source_id=entry.tournament_id,
        reason="tournament",
        parts=xp_rules.tournament_parts(
            [(row.difficulty, row.repeat) for row in rows],
            place=entry.final_place,
            participants=participants,
        ),
        # The day the player last solved something is the day that counts for their streak.
        earned_at=max(row.ended_at for row in rows),
    )


async def finalize(db: AsyncSession, tournament_id: uuid.UUID) -> bool:
    """Stores places and awards XP, if that is due and not done. The caller commits."""
    tournament = await _locked(db, tournament_id)
    if (
        tournament is None
        or tournament.finalized_at is not None
        or tournament.cancelled_at is not None
        or clock.now() < tournament.ends_at + rules.FINALIZE_DELAY
    ):
        return False
    entries = await _entries(db, tournament.id)
    counted = _set_places(entries)
    participants = await _participants(db, counted)
    for entry in counted:
        await _award(db, entry, participants)
    tournament.finalized_at = clock.now()
    return True


async def review(db: AsyncSession, entry_id: uuid.UUID, approve: bool) -> str:
    """Approves or rejects a flagged result. Returns what was done. The caller commits.

    Approving after the end puts the player into the stored ranking and pays their XP, at
    the place they then have. XP already paid to others is never taken back.
    """
    tournament_id = await db.scalar(
        select(TournamentEntry.tournament_id).where(TournamentEntry.id == entry_id)
    )
    if tournament_id is None:
        raise ValueError("there is no such entry")
    tournament = await _locked(db, tournament_id)
    entries = await _entries(db, tournament_id)
    entry = next(e for e in entries if e.id == entry_id)
    allowed = ("pending", "rejected") if approve else ("pending",)
    if entry.review not in allowed:
        raise ValueError(f"the result is {entry.review or 'not flagged'}: nothing to do")
    entry.review = "approved" if approve else "rejected"
    if tournament.finalized_at is not None and approve:
        counted = _set_places(entries)
        await _award(db, entry, await _participants(db, counted))
    return entry.review
