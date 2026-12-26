"""The rules of a move, without database, and against the browser's version of them."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from app.contract.common import ClearCell, SetDigit, ToggleNote
from app.game import board as rules
from engine.grid import PEERS
from tests.game.puzzles import FIXED

PUZZLE, SOLUTION = FIXED[0]
EMPTIES = [cell for cell in range(81) if PUZZLE[cell] == "0"]
GIVEN = next(cell for cell in range(81) if PUZZLE[cell] != "0")
A = EMPTIES[0]
B = next(cell for cell in EMPTIES[1:] if cell in PEERS[A])
FAR = next(cell for cell in EMPTIES if cell not in PEERS[A] and cell != A)
RIGHT = int(SOLUTION[A])
WRONG = RIGHT % 9 + 1


def play(*actions, board=None):
    board = board or rules.new_board(PUZZLE)
    move = None
    for action in actions:
        move = rules.apply(board, SOLUTION, action)
        board = move.board
    return move


def set_(cell, digit):
    return SetDigit(kind="set", cell=cell, digit=digit)


def note(cell, digit):
    return ToggleNote(kind="toggle_note", cell=cell, digit=digit)


def clear(cell):
    return ClearCell(kind="clear", cell=cell)


def test_set_enters_a_digit_and_overwrites_without_clearing():
    move = play(set_(A, RIGHT))
    assert (move.board.grid[A], move.changed, move.mistake) == (str(RIGHT), (A,), False)
    move = play(set_(A, WRONG), board=move.board)
    assert (move.board.grid[A], move.changed, move.mistake) == (str(WRONG), (A,), True)
    move = play(set_(A, RIGHT), board=move.board)
    assert (move.board.grid[A], move.mistake) == (str(RIGHT), False)


def test_set_removes_own_notes_and_that_note_from_peers():
    other = RIGHT % 9 + 1
    before = play(note(A, 1), note(A, 2), note(B, RIGHT), note(B, other), note(FAR, RIGHT)).board
    move = play(set_(A, RIGHT), board=before)
    assert move.board.notes[A] == 0
    assert move.board.notes[B] == 1 << (other - 1)
    assert move.board.notes[FAR] == 1 << (RIGHT - 1)
    assert move.changed == tuple(sorted((A, B)))


@pytest.mark.parametrize(
    "before",
    [[set_(A, RIGHT)], [set_(A, WRONG)]],
    ids=["right", "wrong: not a second mistake"],
)
def test_the_digit_already_there_changes_nothing(before):
    board = play(*before).board
    move = play(set_(A, int(board.grid[A])), board=board)
    assert (move.board, move.changed, move.mistake) == (board, (), False)


def test_the_same_digit_leaves_later_peer_notes_alone():
    board = play(set_(A, RIGHT), note(B, RIGHT)).board
    assert play(set_(A, RIGHT), board=board).board.notes[B] == 1 << (RIGHT - 1)


def test_clear_removes_digit_and_notes_and_an_empty_cell_stays():
    assert play(set_(A, WRONG), clear(A)).board == rules.new_board(PUZZLE)
    assert play(note(A, 3), clear(A)).changed == (A,)
    move = play(clear(A))
    assert (move.changed, move.mistake) == ((), False)


def test_toggle_note_twice_is_no_note():
    move = play(note(A, 1), note(A, 3))
    assert (move.board.notes[A], move.changed) == (0b101, (A,))
    assert play(note(A, 3), board=move.board).board.notes[A] == 0b001


@pytest.mark.parametrize("action", [set_(GIVEN, 1), clear(GIVEN), note(GIVEN, 1)])
def test_a_given_cannot_be_changed(action):
    with pytest.raises(rules.MoveRefused) as refused:
        play(action)
    assert refused.value.reason == "given_cell"


@pytest.mark.parametrize("digit", [RIGHT, WRONG])
def test_no_notes_on_a_cell_with_a_digit(digit):
    with pytest.raises(rules.MoveRefused) as refused:
        play(set_(A, digit), note(A, 1))
    assert refused.value.reason == "cell_filled"


def test_counts_wrong_cells_and_status():
    board = play(set_(A, WRONG), set_(B, int(SOLUTION[B]))).board
    assert rules.wrong_cells(board, SOLUTION) == [A]
    assert rules.filled_cells(board) == 2
    assert rules.status_of(board, SOLUTION, 2, 3) == "active"
    assert rules.status_of(board, SOLUTION, 3, 3) == "failed"
    assert rules.status_of(board, SOLUTION, 30, None) == "active"
    solved = rules.Board(PUZZLE, SOLUTION, board.notes)
    assert rules.status_of(solved, SOLUTION, 2, 3) == "finished"


# --- The same as web/src/board/moves.ts and web/src/practice/game.ts --------

WEB = Path(__file__).parents[3] / "web" / "src"

# Node runs the TypeScript files themselves; they import each other without ".ts".
SCRIPT = """
import { registerHooks } from 'node:module'
import { readFileSync } from 'node:fs'

registerHooks({
  resolve(specifier, context, next) {
    if (specifier.startsWith('.') && !specifier.endsWith('.ts')) {
      return next(specifier + '.ts', context)
    }
    return next(specifier, context)
  },
})

const { applyMove, startGame } = await import(process.argv[1] + '/practice/game.ts')
const { puzzle, solution, games } = JSON.parse(readFileSync(0, 'utf8'))
const output = games.map(({ showMistakes, actions }) => {
  let game = startGame({ puzzle, solution }, showMistakes)
  return actions.map((action) => {
    game = applyMove(game, action)
    const { board, mistakes, status } = game
    const wrong = [...board.wrong_cells].sort((a, b) => a - b)
    return { grid: board.grid, notes: board.notes, wrong, mistakes, status }
  })
})
console.log(JSON.stringify(output))
"""


def random_actions(rng: random.Random, count: int) -> list:
    """Crowded into a few cells, mostly right digits: overwrites, no-ops and notes all happen."""
    cells = [A, B, FAR, GIVEN, *PEERS[A][:8]]
    actions = []
    for _ in range(count):
        cell = rng.choice(cells if rng.random() < 0.6 else EMPTIES)
        right = int(SOLUTION[cell])
        digit = right if rng.random() < 0.7 else rng.randint(1, 9)
        actions.append(rng.choice([set_(cell, digit)] * 4 + [note(cell, digit), clear(cell)]))
    return actions


def judge(actions: list, show_mistakes: bool) -> list:
    """A solo game, as the server plays it."""
    board, mistakes, status, states = rules.new_board(PUZZLE), 0, "active", []
    for action in actions:
        if status == "active":
            try:
                move = rules.apply(board, SOLUTION, action)
            except rules.MoveRefused:
                pass  # the browser ignores what the server refuses
            else:
                board = move.board
                mistakes += move.mistake and show_mistakes
                status = rules.status_of(board, SOLUTION, mistakes, 3 if show_mistakes else None)
        states.append(
            {
                "grid": board.grid,
                "notes": list(board.notes),
                "wrong": rules.wrong_cells(board, SOLUTION) if show_mistakes else [],
                "mistakes": mistakes,
                "status": status,
            }
        )
    return states


def test_the_server_judges_moves_like_the_browser():
    node = shutil.which("node")
    able = "process.exit(process.features.typescript && require('module').registerHooks ? 0 : 1)"
    if not node or subprocess.run([node, "-e", able]).returncode != 0:
        pytest.skip("needs a Node that runs TypeScript files (22.18 or newer)")

    rng = random.Random(4)
    games = [{"showMistakes": bool(i % 2), "actions": random_actions(rng, 250)} for i in range(40)]
    # And one that solves the puzzle, so that finishing is compared too.
    solve = [set_(cell, int(SOLUTION[cell])) for cell in EMPTIES]
    games += [{"showMistakes": show, "actions": solve} for show in (True, False)]

    payload = {
        "puzzle": PUZZLE,
        "solution": SOLUTION,
        "games": [{**g, "actions": [a.model_dump() for a in g["actions"]]} for g in games],
    }
    done = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, "--", WEB.as_uri()],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    ours = [judge(g["actions"], g["showMistakes"]) for g in games]
    for index, (browser, server) in enumerate(zip(json.loads(done.stdout), ours, strict=True)):
        for step, (theirs, expected) in enumerate(zip(browser, server, strict=True)):
            assert theirs == expected, f"game {index}, move {step}"
    endings = {states[-1]["status"] for states in ours}
    assert {"failed", "finished"} <= endings
