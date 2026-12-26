"""The rules of a move, as written in contract/README.md (Rules for moves).

Pure: no database, no web, no clock. Solo, race and co-op judge moves with this, and
web/src/board/moves.ts applies them the same way in the browser.
"""

from dataclasses import dataclass
from typing import Literal

from app.contract.common import ClearCell, MoveAction, SetDigit
from engine.grid import EMPTY, PEERS, SIZE

type Refusal = Literal["given_cell", "cell_filled"]
type Status = Literal["active", "finished", "failed"]


class MoveRefused(Exception):
    def __init__(self, reason: Refusal) -> None:
        super().__init__(reason)
        self.reason: Refusal = reason


@dataclass(frozen=True)
class Board:
    puzzle: str
    """The givens only."""
    grid: str
    """Givens plus the digits entered."""
    notes: tuple[int, ...]
    """One bit mask per cell: digit d is bit d - 1."""


@dataclass(frozen=True)
class Move:
    board: Board
    """The board after the move."""
    changed: tuple[int, ...]
    """Every cell that is now different, ascending. Empty if the move changed nothing."""
    mistake: bool
    """A wrong digit was entered. Whether that is shown or limited is the game's matter."""


def new_board(puzzle: str) -> Board:
    return Board(puzzle=puzzle, grid=puzzle, notes=(0,) * SIZE)


def apply(board: Board, solution: str, action: MoveAction) -> Move:
    """Raises MoveRefused for a move that is not allowed."""
    cell = action.cell
    if board.puzzle[cell] != EMPTY:
        raise MoveRefused("given_cell")
    held = board.grid[cell]
    notes = list(board.notes)
    value = held
    mistake = False

    if isinstance(action, SetDigit):
        value = str(action.digit)
        if value == held:
            return Move(board, (), False)
        notes[cell] = 0
        for peer in PEERS[cell]:
            notes[peer] &= ~(1 << (action.digit - 1))
        mistake = value != solution[cell]
    elif isinstance(action, ClearCell):
        value = EMPTY
        notes[cell] = 0
    else:
        if held != EMPTY:
            raise MoveRefused("cell_filled")
        notes[cell] ^= 1 << (action.digit - 1)

    grid = board.grid[:cell] + value + board.grid[cell + 1 :]
    changed = tuple(
        i for i in range(SIZE) if grid[i] != board.grid[i] or notes[i] != board.notes[i]
    )
    return Move(Board(board.puzzle, grid, tuple(notes)), changed, mistake)


def is_wrong(board: Board, solution: str, cell: int) -> bool:
    return board.grid[cell] not in (EMPTY, solution[cell])


def wrong_cells(board: Board, solution: str) -> list[int]:
    return [cell for cell in range(SIZE) if is_wrong(board, solution, cell)]


def filled_cells(board: Board) -> int:
    """Cells that are not givens and hold a digit, right or wrong."""
    return sum(given == EMPTY != held for given, held in zip(board.puzzle, board.grid, strict=True))


def status_of(board: Board, solution: str, mistakes: int, limit: int | None) -> Status:
    """limit is the number of mistakes that fails the game, None for no limit."""
    if limit is not None and mistakes >= limit:
        return "failed"
    return "finished" if board.grid == solution else "active"
