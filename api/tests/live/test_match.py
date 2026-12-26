"""Quick match: who is paired with whom, waiting, and the rooms it makes."""

import asyncio
import itertools
import uuid
from datetime import timedelta

from sqlalchemy import func, select

from app.db import SessionLocal
from app.game import clock
from app.game.models import SoloGameRow
from app.identity import ratelimit as limits
from app.live import skill
from app.live.matchmaker import Search, choose, matchmaker
from app.live.models import LiveGame, LiveSeat
from app.live.service import live
from app.puzzles.models import Puzzle
from app.social.models import Block
from tests.live.games import Game

numbers = itertools.count()


class Seeker:
    """A player with one search."""

    def __init__(self, player, mode="race", difficulty="easy") -> None:
        self.player = player
        self.mode, self.difficulty = mode, difficulty
        self.search_id = f"search-{next(numbers):06d}"
        self.last: dict = {}

    async def post(self):
        return await self.player.client.post(
            "/api/match",
            json={"search_id": self.search_id, "mode": self.mode, "difficulty": self.difficulty},
        )

    async def poll(self) -> dict:
        response = await self.post()
        assert response.status_code == 200, response.text
        self.last = response.json()
        return self.last

    async def cancel(self) -> None:
        response = await self.player.client.post(
            "/api/match/cancel", json={"search_id": self.search_id}
        )
        assert response.status_code == 200, response.text


async def seekers(player, count, **wanted):
    return [Seeker(await player(), **wanted) for _ in range(count)]


async def match(a: Seeker, b: Seeker) -> str:
    """Both poll until both know."""
    await a.poll()
    second = await b.poll()
    first = await a.poll()
    assert first["status"] == second["status"] == "matched", (first, second)
    assert first["game_id"] == second["game_id"]
    return first["game_id"]


async def games() -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(LiveGame))


async def block(who, whom) -> None:
    async with SessionLocal() as db, db.begin():
        db.add(
            Block(
                blocker_id=uuid.UUID(who.user_id),
                blocked_id=uuid.UUID(whom.user_id),
                created_at=clock.now(),
            )
        )


async def wait(clock_, seconds: float, *waiting: Seeker) -> None:
    """Time passes while these go on polling."""
    while seconds > 0:
        step = min(seconds, 5)
        clock_.advance(seconds=step)
        seconds -= step
        for seeker in waiting:
            await seeker.poll()


async def connect(game_id: str, *found: Seeker):
    sockets = []
    for seeker in found:
        socket = await seeker.player.join(game_id)
        joined = await socket.expect("joined")
        state = await socket.expect("state")
        assert joined["quick"] and state["ready_by"]
        sockets.append(socket)
    if len(sockets) == 2:
        await sockets[0].expect("player_joined")
    return sockets


async def test_two_are_paired_and_play_as_in_any_room(player, frozen_clock):
    a, b = await seekers(player, 2)
    assert await a.poll() == {"status": "waiting", "game_id": None, "elsewhere": []}
    game_id = (await b.poll())["game_id"]
    assert game_id and (await a.poll())["game_id"] == game_id
    sa, sb = await connect(game_id, a, b)
    sa.send("ready", ready=True)
    await sb.expect("player_ready")
    sb.send("ready", ready=True)
    await sa.expect("player_ready")
    await sa.expect("countdown")
    frozen_clock.advance(seconds=4)
    await live.sweep()
    state = await sa.expect("state")
    assert state["status"] == "active" and state["ready_by"] is None
    # Once started, the time to be ready means nothing.
    frozen_clock.advance(seconds=100)
    await live.sweep()
    await sa.nothing()


async def test_only_the_same_mode_and_difficulty(player):
    race, coop, medium = (
        Seeker(await player()),
        Seeker(await player(), mode="coop"),
        Seeker(await player(), difficulty="medium"),
    )
    for seeker in (race, coop, medium):
        assert (await seeker.poll())["status"] == "waiting"
    # Where somebody of the same mode waits is offered, and nothing of other modes.
    assert (await race.poll())["elsewhere"] == ["medium"]
    assert (await medium.poll())["elsewhere"] == ["easy"]
    assert (await coop.poll())["elsewhere"] == []
    assert await games() == 0
    await match(medium, Seeker(await player(), difficulty="medium"))


async def test_who_waited_longer_comes_first(player, frozen_clock):
    first, second = await seekers(player, 2)
    await block(first.player, second.player)
    await first.poll()
    frozen_clock.advance(seconds=2)
    await second.poll()
    third = Seeker(await player())
    game_id = (await third.poll())["game_id"]
    assert (await first.poll())["game_id"] == game_id
    assert (await second.poll())["status"] == "waiting"


async def test_many_at_the_same_moment(player):
    found = await seekers(player, 9)
    await asyncio.gather(*(s.poll() for s in found))
    results = await asyncio.gather(*(s.poll() for s in found))
    matched = [r for r in results if r["status"] == "matched"]
    assert len(matched) == 8 and len({r["game_id"] for r in matched}) == 4
    assert await games() == 4
    async with SessionLocal() as db:
        seated = list(await db.scalars(select(LiveSeat.user_id)))
    assert len(seated) == len(set(seated)) == 8


async def test_two_tabs_never_play_each_other(player):
    a = await player()
    old, new = Seeker(a), Seeker(a)
    await old.poll()
    assert (await new.poll())["status"] == "waiting"
    # The first tab is told, and does not take the search back.
    assert (await old.poll())["status"] == "stopped"
    assert (await new.poll())["status"] == "waiting"
    assert await games() == 0


async def test_blocked_players_are_never_paired_and_not_told(player, frozen_clock):
    for way in ("a blocks b", "b blocks a"):
        matchmaker.reset()
        a, b = await seekers(player, 2)
        pair = (a, b) if way == "a blocks b" else (b, a)
        await block(pair[0].player, pair[1].player)
        await a.poll()
        await b.poll()
        await wait(frozen_clock, 60, a, b)
        # Exactly what somebody alone is told.
        alone = {"status": "waiting", "game_id": None, "elsewhere": []}
        assert a.last == alone and b.last == alone
        other = Seeker(await player(), difficulty="medium")
        await other.poll()
        assert (await a.poll())["elsewhere"] == ["medium"]
        await block(a.player, other.player)
        assert (await a.poll())["elsewhere"] == []
    assert await games() == 0


async def test_the_same_two_are_not_paired_again_while_others_wait(player, frozen_clock):
    a, b = await seekers(player, 2)
    await match(a, b)
    again_a, again_b = Seeker(a.player), Seeker(b.player)
    await again_a.poll()
    assert (await again_b.poll())["status"] == "waiting"
    other = Seeker(await player())
    game_id = (await other.poll())["game_id"]
    assert game_id and (await again_a.poll())["game_id"] == game_id
    assert (await again_b.poll())["status"] == "waiting"


async def test_the_same_two_alone_are_paired_again_after_a_moment(player, frozen_clock):
    a, b = await seekers(player, 2)
    await match(a, b)
    a, b = Seeker(a.player), Seeker(b.player)
    await a.poll()
    await b.poll()
    await wait(frozen_clock, 10, a, b)
    assert a.last["status"] == "waiting"
    await wait(frozen_clock, 5, a, b)
    assert a.last["status"] == "matched" and b.last["game_id"] == a.last["game_id"]


async def test_cancelling(player):
    a, b = await seekers(player, 2)
    await a.poll()
    await a.cancel()
    # A poll that was on its way does not bring the search back.
    assert (await a.poll())["status"] == "stopped"
    assert (await b.poll())["status"] == "waiting"
    assert await games() == 0


async def test_cancelling_just_after_the_pairing_ends_the_match(player):
    a, b = await seekers(player, 2)
    await a.poll()
    game_id = (await b.poll())["game_id"]
    (sb,) = await connect(game_id, b)
    await a.cancel()
    assert (await sb.expect("match_closed"))["reason"] == "partner_missing"
    assert await sb.closed() == 4410
    assert await games() == 0


async def test_a_lost_connection_ends_the_waiting(player, frozen_clock):
    a, b = await seekers(player, 2)
    await a.poll()
    frozen_clock.advance(seconds=9)
    assert (await b.poll())["status"] == "waiting"
    # Back again: the same search starts over, and finds the other.
    assert (await a.poll())["status"] == "matched"


async def test_a_short_gap_does_not(player, frozen_clock):
    a, b = await seekers(player, 2)
    await a.poll()
    frozen_clock.advance(seconds=8)
    assert (await b.poll())["status"] == "matched"


async def test_after_a_restart_the_next_poll_waits_again(player):
    a, b = await seekers(player, 2)
    await a.poll()
    matchmaker.reset()
    assert (await b.poll())["status"] == "waiting"
    assert (await a.poll())["status"] == "matched"


async def test_needs_a_session_and_an_origin(player, make_client):
    stranger = make_client()
    body = {"search_id": "search-unknown", "mode": "race", "difficulty": "easy"}
    assert (await stranger.post("/api/match", json=body)).status_code == 401
    elsewhere = make_client(origin="https://evil.example")
    assert (await elsewhere.post("/api/match", json=body)).status_code == 403


async def test_no_puzzles(player):
    response = await Seeker(await player(), difficulty="expert").post()
    assert response.status_code == 503


async def test_joining_and_leaving_again_and_again_is_limited(player):
    a = await player()
    for _ in range(limits.MATCH_STARTS_PER_USER.count):
        seeker = Seeker(a)
        await seeker.poll()
        await seeker.cancel()
    response = await Seeker(a).post()
    assert response.status_code == 429 and int(response.headers["retry-after"]) > 0
    # Others are not affected.
    await Seeker(await player()).poll()


async def test_polls_are_limited_but_do_not_count_as_starts(player):
    a = Seeker(await player())
    for _ in range(limits.MATCH_POLLS_PER_USER.count):
        await a.poll()
    assert (await a.post()).status_code == 429


# --- The room of a quick match ----------------------------------------------


async def test_nobody_else_can_come_in(player):
    a, b, c = await seekers(player, 3)
    game_id = await match(a, b)
    sa, _ = await connect(game_id, a, b)
    async with SessionLocal() as db:
        code = (await db.get(LiveGame, uuid.UUID(game_id))).join_code
    assert (await c.player.client.get(f"/api/rooms/{code}")).status_code == 404
    third = await c.player.join(game_id)
    assert (await third.expect("error"))["code"] == "not_found"


async def test_who_never_connects_ends_the_match(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    (sa,) = await connect(game_id, a)
    sa.send("ready", ready=True)
    await sa.nothing()
    frozen_clock.advance(seconds=14)
    await live.sweep()
    await sa.nothing()
    frozen_clock.advance(seconds=1)
    await live.sweep()
    assert (await sa.expect("match_closed"))["reason"] == "partner_missing"
    assert await sa.closed() == 4410
    assert await games() == 0


async def test_who_does_not_press_ready_ends_the_match(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    sa, sb = await connect(game_id, a, b)
    sa.send("ready", ready=True)
    await sb.expect("player_ready")
    frozen_clock.advance(seconds=29)
    await live.sweep()
    await sa.nothing()
    frozen_clock.advance(seconds=1)
    await live.sweep()
    assert (await sa.expect("match_closed"))["reason"] == "partner_missing"
    assert (await sb.expect("match_closed"))["reason"] == "you_missing"
    assert await sa.closed() == await sb.closed() == 4410
    assert await games() == 0


async def test_nobody_comes_at_all(player, frozen_clock):
    a, b = await seekers(player, 2)
    await match(a, b)
    frozen_clock.advance(seconds=15)
    await live.sweep()
    assert await games() == 0


async def test_leaving_before_the_start_ends_the_match(player):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    sa, sb = await connect(game_id, a, b)
    sb.send("leave")
    assert (await sa.expect("match_closed"))["reason"] == "partner_missing"
    assert await sb.closed() == 1000
    assert sb.log[-1]["type"] != "match_closed"
    assert await games() == 0


async def test_a_stopped_countdown_gives_a_little_more_time_but_not_for_ever(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    sa, sb = await connect(game_id, a, b)
    started = clock.now()
    for second in (28, 37, 46, 55):
        frozen_clock.advance(seconds=(started + timedelta(seconds=second) - clock.now()).seconds)
        sa.send("ready", ready=True)
        await sb.expect("player_ready")
        sb.send("ready", ready=True)
        await sa.expect("player_ready")
        await sa.expect("countdown")
        sa.send("ready", ready=False)
        await sb.expect("countdown")
        await sb.expect("player_ready")
        ready_by = (await sb.expect("countdown_cancelled"))["ready_by"]
        await sa.expect("countdown_cancelled")
        await sb.nothing()
        sb.send("ready", ready=False)
        await sa.expect("player_ready")
    assert ready_by == (started + timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
    frozen_clock.advance(seconds=5)
    await live.sweep()
    assert (await sa.expect("match_closed"))["reason"] == "you_missing"


async def test_after_a_restart_a_quick_room_gets_a_grace(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    sockets = await connect(game_id, a, b)
    for socket in sockets:
        await socket.kill()
    live.reset()
    matchmaker.reset()
    frozen_clock.advance(seconds=300)
    await live.recover()
    assert await games() == 1
    frozen_clock.advance(seconds=30)
    await live.sweep()
    assert await games() == 0


async def test_a_rematch_is_as_closed_as_the_match(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    sa, sb = await connect(game_id, a, b)
    game = Game({"game_id": game_id, "join_code": ""}, a.player, b.player, sa, sb)
    sa.send("ready", ready=True)
    await sb.expect("player_ready")
    sb.send("ready", ready=True)
    await sa.expect("player_ready")
    frozen_clock.advance(seconds=4)
    await live.sweep()
    game.sa.send("give_up")
    for socket in (sa, sb):
        while (await socket.receive())["type"] != "finished":
            pass
    sa.send("rematch")
    await sb.expect("rematch_requested")
    sb.send("rematch")
    new = await sa.expect("rematch_ready")
    assert (await a.player.client.get(f"/api/rooms/{new['join_code']}")).status_code == 404
    again = await a.player.join(new["game_id"])
    assert (await again.expect("joined"))["quick"]


# --- Skill -----------------------------------------------------------------


def seeking(skill_: float, waited: float = 0) -> Search:
    now = clock.now()
    return Search(
        uuid.uuid4(), "search", "race", "easy", skill_, now - timedelta(seconds=waited), now
    )


def test_the_closest_skill_is_preferred(frozen_clock):
    me = seeking(0.0)
    near, far = seeking(0.2, waited=1), seeking(0.4, waited=9)
    assert choose(me, [far, near], set(), clock.now()) is near
    # Equally close: who waited longer.
    same = seeking(-0.2, waited=5)
    assert choose(me, [near, same], set(), clock.now()) is same


def test_the_accepted_difference_widens_with_waiting(frozen_clock):
    other = seeking(2.0)
    assert choose(seeking(0.0), [other], set(), clock.now()) is None
    # Either one's waiting counts.
    assert choose(seeking(0.0, waited=14), [other], set(), clock.now()) is None
    assert choose(seeking(0.0, waited=15), [other], set(), clock.now()) is other
    assert choose(seeking(2.0), [seeking(0.0, waited=15)], set(), clock.now())
    # In the end anybody will do.
    assert choose(seeking(0.0, waited=30), [seeking(9.0)], set(), clock.now())


def test_who_has_waited_long_comes_first(frozen_clock):
    close, waiting = seeking(0.0, waited=2), seeking(3.0, waited=31)
    assert choose(seeking(0.0), [close, waiting], set(), clock.now()) is waiting


async def add_solo(user_id: str, *milliseconds: int, difficulty: str = "easy") -> None:
    async with SessionLocal() as db, db.begin():
        puzzles = list(await db.scalars(select(Puzzle.id).where(Puzzle.difficulty == difficulty)))
        for index, ms in enumerate(milliseconds):
            now = clock.now() + timedelta(seconds=index)
            db.add(
                SoloGameRow(
                    user_id=uuid.UUID(user_id),
                    puzzle_id=puzzles[0],
                    status="finished",
                    show_mistakes=True,
                    grid="1" * 81,
                    notes=[0] * 81,
                    elapsed_ms=ms,
                    started_at=now,
                    ended_at=now,
                )
            )


async def skill_of(person, difficulty: str = "easy") -> float:
    async with SessionLocal() as db:
        return await skill.of(db, uuid.UUID(person.user_id), difficulty)


async def test_skill_from_finished_games(player):
    new, fast, slow, other = [await player() for _ in range(4)]
    assert await skill_of(new) == skill.DEFAULT
    await add_solo(fast.user_id, *[150_000] * 6)
    await add_solo(slow.user_id, *[1_200_000] * 6)
    assert await skill_of(fast) < 0 < skill.DEFAULT < await skill_of(slow)
    # One game moves a newcomer only part of the way.
    await add_solo(new.user_id, 37_500)
    assert -2 < await skill_of(new) < skill.DEFAULT
    # Nothing at this difficulty: the others serve.
    await add_solo(other.user_id, *[150_000] * 6, difficulty="medium")
    assert await skill_of(other, "easy") < 0


async def test_race_results_count_for_both(player, frozen_clock):
    a, b = await seekers(player, 2)
    game_id = await match(a, b)
    async with SessionLocal() as db, db.begin():
        puzzle_id = await db.scalar(select(Puzzle.id).limit(1))
        game = await db.get(LiveGame, uuid.UUID(game_id))
        seats = list(await db.scalars(select(LiveSeat).where(LiveSeat.game_id == game.id)))
        game.status, game.starts_at, game.ended_at = "finished", clock.now(), clock.now()
        game.puzzle_id = puzzle_id
        for seat in seats:
            won = str(seat.user_id) == a.player.user_id
            seat.outcome = "won" if won else "lost"
            seat.duration_ms = 75_000 if won else None
            seat.ended_at = clock.now()
    winner, loser = await skill_of(a.player), await skill_of(b.player)
    assert winner < loser < skill.DEFAULT


async def test_pairing_prefers_alike_players(player, frozen_clock):
    slow, fast, also_fast = await seekers(player, 3)
    await add_solo(slow.player.user_id, *[2_400_000] * 8)
    for seeker in (fast, also_fast):
        await add_solo(seeker.player.user_id, *[100_000] * 8)
    await slow.poll()
    frozen_clock.advance(seconds=2)
    assert (await fast.poll())["status"] == "waiting"
    game_id = (await also_fast.poll())["game_id"]
    assert (await fast.poll())["game_id"] == game_id
    # Alone with each other they are matched in the end.
    newcomer = Seeker(await player())
    await newcomer.poll()
    await wait(frozen_clock, 30, slow, newcomer)
    assert slow.last["status"] == "matched"


async def test_skill_is_told_to_nobody(player, frozen_clock):
    a, b = await seekers(player, 2)
    await add_solo(a.player.user_id, 100_000)
    await a.poll()
    await b.poll()
    await wait(frozen_clock, 10, a, b)
    game_id = a.last["game_id"]
    sockets = await connect(game_id, a, b)
    said = str([a.last, b.last, *[s.log for s in sockets]]).lower()
    assert game_id and "skill" not in said and "level" not in said and "rating" not in said
