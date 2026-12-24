"""Board geometry and the grid string format, shared by every part of the engine.

A grid is an 81-character string, row by row: digits 1-9, and 0 for an empty cell.
Cells are numbered 0-80 in the same order.
"""

SIZE = 81
DIGITS = "123456789"
EMPTY = "0"

ROWS = tuple(tuple(range(r * 9, r * 9 + 9)) for r in range(9))
COLUMNS = tuple(tuple(range(c, SIZE, 9)) for c in range(9))
BOXES = tuple(
    tuple((top + r) * 9 + left + c for r in range(3) for c in range(3))
    for top in (0, 3, 6)
    for left in (0, 3, 6)
)
UNITS = ROWS + COLUMNS + BOXES

# PEERS[cell]: the 20 other cells sharing a row, column or box with it, in ascending order.
PEERS = tuple(
    tuple(sorted({other for unit in UNITS if cell in unit for other in unit} - {cell}))
    for cell in range(SIZE)
)


def check_grid(grid: str) -> None:
    """Raise ValueError unless grid is well formed. Conflicting clues are not checked."""
    if not isinstance(grid, str):
        raise ValueError(f"grid must be a string, not {type(grid).__name__}")
    if len(grid) != SIZE:
        raise ValueError(f"grid must be {SIZE} characters, got {len(grid)}")
    bad = next((char for char in grid if char != EMPTY and char not in DIGITS), None)
    if bad is not None:
        raise ValueError(f"grid may only contain the digits 0-9, got {bad!r}")
