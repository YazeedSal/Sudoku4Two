"""A few fixed puzzles, so that no test depends on a filled bank."""

import uuid

from app.puzzles.models import LEVEL_POOL, ROOM_POOL, Puzzle

# (clues, solution), each with one solution.
FIXED = (
    (
        "370004008865701300240008609908400207734920800010873004023100496097602000080049005",
        "379264518865791342241538679958416237734925861612873954523187496497652183186349725",
    ),
    (
        "753002061890006037104573200080257940000469810020008700000034090370985020908020075",
        "753892461892146537164573289681257943537469812429318756215734698376985124948621375",
    ),
    (
        "402010000617085230800470100300126759026750843570000010003000920000260385250390067",
        "492613578617985234835472196384126759126759843579834612763548921941267385258391467",
    ),
    (
        "904850000035176480100409530001092004708305096620740000010900768090200305003087921",
        "974853612235176489186429537351692874748315296629748153512934768897261345463587921",
    ),
)


def rows() -> list[Puzzle]:
    """Easy levels 1 and 2, medium level 1, and one room puzzle."""
    places = (("easy", 1), ("easy", 2), ("medium", 1), ("easy", None))
    return [
        Puzzle(
            id=uuid.uuid4(),
            clues=clues,
            solution=solution,
            difficulty=difficulty,
            score=40 + index,
            hardest_technique="hidden_single",
            pool=ROOM_POOL if number is None else LEVEL_POOL,
            number=number,
        )
        for index, ((clues, solution), (difficulty, number)) in enumerate(
            zip(FIXED, places, strict=True)
        )
    ]
