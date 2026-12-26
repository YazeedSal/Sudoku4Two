import asyncio
import logging

from tests.tournaments.conftest import SOLUTIONS


def empty_cells(puzzle: dict) -> list[int]:
    return [i for i, digit in enumerate(puzzle["board"]["grid"]) if digit == "0"]


def right(puzzle: dict, cell: int) -> int:
    return int(SOLUTIONS[puzzle["board"]["puzzle"]][cell])


async def test_nothing_is_sent_before_the_start(make_player, frozen_clock, sql):
    host = await make_player()
    guest = await make_player(account=False)
    tournament = await host.create()
    await guest.join(tournament)
    bodies = []
    for player in (host, guest):
        path = f"/{tournament['tournament_id']}"
        play = await player.play(tournament)
        assert play["status"] == "upcoming" and play["puzzle"] is None
        standings = await player.standings(tournament)
        assert standings["top"] == [] and standings["you"] is None
        bodies += [play, standings, await player.get(path), await player.get("")]
        await player.move(tournament, 1, 0, 1, status=409)
        await player.skip(tournament, 1, status=409)
    rows = await sql("SELECT clues FROM puzzles")
    assert not [c for (c,) in rows for body in bodies if c in str(body)]
    started = await sql(
        "SELECT count(*) FROM tournament_entries WHERE puzzle_started_at IS NOT NULL"
    )
    assert started[0][0] == 0


async def test_everyone_gets_the_same_sequence_one_at_a_time(private, sql, caplog):
    caplog.set_level(logging.DEBUG)
    host, guest, tournament = private
    sequence = [
        clues
        for (clues,) in await sql(
            "SELECT clues FROM tournament_puzzles t JOIN puzzles p ON p.id = t.puzzle_id "
            "ORDER BY position"
        )
    ]
    for player in (host, guest):
        seen = []
        for number in (1, 2, 3):
            play = await player.play(tournament)
            assert play["puzzle"]["number"] == number
            # Only the current one: the next is nowhere.
            assert not [c for c in sequence[number:] if c in str(play)]
            seen.append(play["puzzle"]["board"]["puzzle"])
            answer = await player.solve(tournament)
            assert answer["solved"] and answer["puzzle_number"] == number
            assert answer["play"]["puzzle"]["number"] == number + 1
            assert answer["play"]["solved_count"] == number
        assert seen == sequence[:3]
    assert not [s for s in SOLUTIONS.values() if s in caplog.text]


async def test_a_full_but_wrong_grid_is_not_solved(private, frozen_clock):
    host, _, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    first, *rest = empty_cells(puzzle)
    await host.move(tournament, 1, first, right(puzzle, first) % 9 + 1)
    frozen_clock.advance(seconds=10)
    for cell in rest:
        answer = await host.move(tournament, 1, cell, right(puzzle, cell))
    assert not answer["solved"] and answer["play"]["puzzle"]["number"] == 1
    assert answer["play"]["puzzle"]["board"]["wrong_cells"] == [first]


async def test_a_wrong_digit_freezes_that_player_for_ten_seconds(private, frozen_clock):
    host, guest, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    a, b = empty_cells(puzzle)[:2]
    wrong = await host.move(tournament, 1, a, right(puzzle, a) % 9 + 1, move_id="wrong-move")
    assert wrong["changes"][0]["wrong"] and wrong["play"]["puzzle"]["mistakes"] == 1
    assert wrong["play"]["locked_until"] == "2026-12-26T12:15:10Z"
    refused = await host.move(tournament, 1, b, right(puzzle, b), status=409)
    assert refused["error"]["code"] == "penalty"
    assert (await host.skip(tournament, 1, status=409))["error"]["code"] == "penalty"
    # A resend of the accepted move is answered, the same way.
    again = await host.move(tournament, 1, a, right(puzzle, a) % 9 + 1, move_id="wrong-move")
    assert again["seq"] == wrong["seq"] and again["changes"] == wrong["changes"]
    assert again["play"]["puzzle"]["mistakes"] == 1
    # The other player is not held up.
    await guest.play(tournament)
    await guest.move(tournament, 1, a, right(puzzle, a))
    frozen_clock.advance(seconds=10)
    assert (await host.move(tournament, 1, b, right(puzzle, b)))["play"]["locked_until"] is None


async def test_resends_and_reused_ids(private):
    host, _, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    cells = empty_cells(puzzle)
    for cell in cells[:-1]:
        await host.move(tournament, 1, cell, right(puzzle, cell))
    last = cells[-1]
    first = await host.move(tournament, 1, last, right(puzzle, last), move_id="the-last-one")
    again = await host.move(tournament, 1, last, right(puzzle, last), move_id="the-last-one")
    assert first["solved"] and again["solved"]
    assert again["seq"] == first["seq"] and again["play"]["solved_count"] == 1
    other = await host.move(tournament, 1, last, 1 + right(puzzle, last) % 9,
                            move_id="the-last-one", status=409)  # fmt: skip
    assert other["error"]["code"] == "move_id_reused"
    # A late move for the puzzle before must not land on the next one.
    late = await host.move(tournament, 1, last, right(puzzle, last), status=409)
    assert late["error"]["code"] == "wrong_puzzle"


async def test_parallel_moves(private, sql):
    host, _, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    cells = empty_cells(puzzle)
    answers = await asyncio.gather(
        *(
            host.move(tournament, 1, c, right(puzzle, c), move_id=f"para-{c:04d}")
            for c in cells[:-1]
        )
    )
    assert sorted(a["seq"] for a in answers) == list(range(1, len(cells)))
    last = cells[-1]
    finals = await asyncio.gather(
        *(
            host.move(tournament, 1, last, right(puzzle, last), move_id="same-id-1")
            for _ in range(4)
        )
    )
    assert all(a["solved"] for a in finals)
    assert (await sql("SELECT max(solved_count), count(*) FROM tournament_entries"))[0] == (1, 2)
    assert (await sql("SELECT count(*) FROM tournament_solves"))[0][0] == 1


async def test_the_end_is_exact(private, frozen_clock):
    host, guest, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    a, b = empty_cells(puzzle)[:2]
    frozen_clock.advance(minutes=60, microseconds=-1)
    await host.move(tournament, 1, a, right(puzzle, a), move_id="just-in-time")
    frozen_clock.advance(microseconds=1)
    refused = await host.move(tournament, 1, b, right(puzzle, b), status=409)
    assert refused["error"]["code"] == "tournament_not_running"
    await host.skip(tournament, 1, status=409)
    again = await host.move(tournament, 1, a, right(puzzle, a), move_id="just-in-time")
    assert again["play"]["status"] == "ended" and again["play"]["puzzle"] is None
    assert (await guest.play(tournament))["puzzle"] is None


async def test_leaving_and_coming_back_and_joining_late(private, make_player, frozen_clock):
    host, _, tournament = private
    puzzle = (await host.play(tournament))["puzzle"]
    cell = empty_cells(puzzle)[0]
    await host.move(tournament, 1, cell, right(puzzle, cell))
    frozen_clock.advance(minutes=30)
    back = await host.play(tournament)
    assert back["puzzle"]["board"]["grid"][cell] == str(right(puzzle, cell))
    assert back["ends_at"] == tournament_end(back)

    late = await make_player(account=False)
    frozen_clock.advance(minutes=25, seconds=-1)
    await late.join(tournament)
    play = await late.play(tournament)
    assert play["puzzle"]["number"] == 1 and play["ends_at"] == back["ends_at"]
    too_late = await make_player(account=False)
    frozen_clock.advance(seconds=1)
    assert (await too_late.join(tournament, status=409))["error"]["code"] == "join_closed"
    # Who has joined may join again and play on.
    await late.join(tournament)


def tournament_end(play: dict) -> str:
    assert play["starts_at"] == "2026-12-26T12:15:00Z"
    return "2026-12-26T13:15:00Z"


async def test_skipping_once_in_ten_minutes(private, frozen_clock, sql):
    host, _, tournament = private
    await host.play(tournament)
    skipped = await host.skip(tournament, 1)
    assert skipped["puzzle"]["number"] == 2 and skipped["solved_count"] == 0
    assert skipped["skip_available_at"] == "2026-12-26T12:25:00Z"
    # Sending it again does not skip another.
    assert (await host.skip(tournament, 1))["puzzle"]["number"] == 2
    assert (await host.skip(tournament, 2, status=409))["error"]["code"] == "skip_not_ready"
    assert (await host.skip(tournament, 3, status=409))["error"]["code"] == "wrong_puzzle"
    frozen_clock.advance(minutes=10)
    assert (await host.skip(tournament, 2))["puzzle"]["number"] == 3
    assert (await host.standings(tournament))["you"]["solved"] == 0


async def test_the_end_of_the_sequence(private, sql, frozen_clock):
    host, _, tournament = private
    await sql("DELETE FROM tournament_puzzles WHERE position > 0")
    await host.play(tournament)
    answer = await host.solve(tournament)
    assert answer["play"]["all_solved"] and answer["play"]["puzzle"] is None
    assert answer["play"]["status"] == "running"


async def test_only_players_play(private, make_player):
    _, _, tournament = private
    stranger = await make_player()
    path = f"/{tournament['tournament_id']}"
    for suffix in ("", "/play", "/standings"):
        await stranger.get(path + suffix, status=404)
    await stranger.move(tournament, 1, 0, 1, status=404)
