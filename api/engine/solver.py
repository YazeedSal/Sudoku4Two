"""Backtracking solver over bitmasks.

The search state is one 81-bit integer per digit, with bit c set while the digit can
still go in cell c (a filled cell keeps the bit of its digit only). That lets one
integer operation look at all 81 cells at once. Before guessing, the solver fills
every cell that has one candidate and every digit that has one place left in a row,
column or box, then branches on a cell with the fewest candidates.
"""

from collections.abc import Callable, Iterator

from engine.grid import DIGITS, EMPTY, PEERS, SIZE, UNITS, check_grid

_ALL = (1 << SIZE) - 1
_UNIT_MASKS = tuple(sum(1 << cell for cell in unit) for unit in UNITS)
_PEER_MASKS = tuple(sum(1 << cell for cell in peers) for peers in PEERS)


class _State:
    __slots__ = ("boards", "unsolved")

    def __init__(self, boards: list[int], unsolved: int) -> None:
        self.boards = boards
        self.unsolved = unsolved

    def copy(self) -> "_State":
        return _State(self.boards.copy(), self.unsolved)

    def place(self, cell: int, digit: int) -> bool:
        """Put digit (0-8) in cell. False if it is no longer a candidate there."""
        bit = 1 << cell
        boards = self.boards
        if not boards[digit] & bit:
            return False
        keep = ~bit
        for other in range(9):
            boards[other] &= keep
        boards[digit] = (boards[digit] & ~_PEER_MASKS[cell]) | bit
        self.unsolved &= keep
        return True

    def candidates(self, cell: int) -> list[int]:
        bit = 1 << cell
        return [digit for digit, board in enumerate(self.boards) if board & bit]

    def propagate(self) -> bool:
        """Fill all forced cells. False if the state has no solution."""
        boards = self.boards
        while True:
            once = twice = 0
            for board in boards:
                twice |= once & board
                once |= board
            if once != _ALL:
                return False  # some cell has no candidate left
            singles = self.unsolved & ~twice
            if singles:
                while singles:
                    bit = singles & -singles
                    singles ^= bit
                    cell = bit.bit_length() - 1
                    digits = self.candidates(cell)
                    if not digits:
                        return False
                    self.place(cell, digits[0])
                continue
            placed = False
            for digit in range(9):
                for unit in _UNIT_MASKS:
                    spots = boards[digit] & unit
                    if not spots:
                        return False  # no place left for this digit
                    if not spots & (spots - 1) and spots & self.unsolved:
                        self.place(spots.bit_length() - 1, digit)
                        placed = True
            if not placed:
                return True

    def branch_cell(self) -> int:
        """The unsolved cell with the fewest candidates (the lowest numbered on a tie)."""
        once = twice = thrice = 0
        for board in self.boards:
            thrice |= twice & board
            twice |= once & board
            once |= board
        pairs = self.unsolved & twice & ~thrice
        if pairs:
            return (pairs & -pairs).bit_length() - 1
        cells = (cell for cell in range(SIZE) if self.unsolved >> cell & 1)
        return min(cells, key=lambda cell: len(self.candidates(cell)))


def _load(grid: str) -> _State | None:
    """The state for a well formed grid, or None if its clues conflict."""
    check_grid(grid)
    state = _State([_ALL] * 9, _ALL)
    for cell, char in enumerate(grid):
        if char != EMPTY and not state.place(cell, DIGITS.index(char)):
            return None
    return state


def _search(state: _State, order: Callable[[list[int]], None] | None = None) -> Iterator[_State]:
    """Yield every solved state reachable from state, which is modified.

    order, if given, reorders the digits to try at each guess in place.
    """
    if not state.propagate():
        return
    if not state.unsolved:
        yield state
        return
    cell = state.branch_cell()
    digits = state.candidates(cell)
    if order is not None:
        order(digits)
    for digit in digits:
        child = state.copy()
        child.place(cell, digit)
        yield from _search(child, order)


def _to_grid(state: _State) -> str:
    return "".join(DIGITS[state.candidates(cell)[0]] for cell in range(SIZE))


def solve(grid: str) -> str | None:
    """A solution of grid, or None if there is none.

    If there are several solutions, one of them is returned, always the same one.
    """
    state = _load(grid)
    if state is None:
        return None
    solved = next(_search(state), None)
    return None if solved is None else _to_grid(solved)


def count_solutions(grid: str, limit: int = 2) -> int:
    """The number of solutions of grid, counting no further than limit (at least 1)."""
    if limit < 1:
        raise ValueError(f"limit must be at least 1, got {limit}")
    state = _load(grid)
    if state is None:
        return 0
    count = 0
    for _ in _search(state):
        count += 1
        if count == limit:
            break
    return count
