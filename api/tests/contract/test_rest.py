import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contract import rest

EMPTY = "0" * 81
TIME = "2026-12-24T12:00:00Z"
MOVE_ID = "move-0001"
BOARD = {"puzzle": EMPTY, "grid": EMPTY, "notes": [0] * 81, "wrong_cells": [3]}
GAME = {
    "game_id": "g1",
    "level_id": "l1",
    "difficulty": "hard",
    "status": "active",
    "paused": False,
    "seq": 0,
    "board": BOARD,
    "show_mistakes": True,
    "mistake_limit": 3,
    "mistakes": 1,
    "filled_cells": 0,
    "elapsed_ms": 0,
    "started_at": TIME,
    "result": None,
}
HIDDEN_GAME = {
    **GAME,
    "board": {**BOARD, "wrong_cells": []},
    "show_mistakes": False,
    "mistake_limit": None,
    "mistakes": None,
}
LEVEL = {
    "level_id": "l1",
    "difficulty": "easy",
    "number": 1,
    "completed": False,
    "best_time_ms": None,
    "active_game_id": None,
}
RESULT = {
    "player_id": "p1",
    "outcome": "solved",
    "filled_cells": 40,
    "mistakes": 1,
    "duration_ms": 5,
}

VALID = [
    (rest.LevelQuery, {"difficulty": "easy", "page": 2, "page_size": 100}),
    (
        rest.LevelPage,
        {
            "items": [
                {**LEVEL, "completed": True, "best_time_ms": 90000, "active_game_id": "g1"},
                LEVEL,
            ],
            "page": 1,
            "page_size": 20,
            "total": 1,
        },
    ),
    (rest.StartSoloGameRequest, {"level_id": "l1", "show_mistakes": False}),
    (rest.SoloGame, GAME),
    (rest.SoloGame, {**GAME, "status": "failed", "mistakes": 3}),
    (rest.SoloGame, HIDDEN_GAME),
    (rest.SoloGame, {**GAME, "status": "finished", "result": RESULT}),
    (rest.SoloGame, {**HIDDEN_GAME, "status": "finished", "result": {**RESULT, "mistakes": None}}),
    (rest.SoloMoveRequest, {"move_id": MOVE_ID, "action": {"kind": "clear", "cell": 5}}),
    (
        rest.SoloMoveResponse,
        {
            "move_id": MOVE_ID,
            "seq": 1,
            "changes": [{"cell": 5, "digit": 0, "notes": 0, "wrong": False}],
            "mistakes": 0,
            "filled_cells": 0,
            "status": "active",
            "elapsed_ms": 10,
            "result": None,
        },
    ),
    (rest.CreateRoomRequest, {"mode": "coop", "difficulty": "expert"}),
    (
        rest.Room,
        {
            "game_id": "g1",
            "join_code": "XYZ789",
            "mode": "race",
            "difficulty": "easy",
            "status": "waiting",
            "player_count": 1,
        },
    ),
    (
        rest.ErrorResponse,
        {"error": {"code": "game_paused", "message": "Paused.", "fields": []}},
    ),
]

INVALID = [
    (rest.LevelSummary, {**LEVEL, "completed": True}),
    (rest.LevelSummary, {**LEVEL, "best_time_ms": 5}),
    (rest.SoloGame, {**HIDDEN_GAME, "status": "finished", "result": RESULT}),
    (rest.LevelQuery, {"difficulty": "extreme"}),
    (rest.LevelQuery, {"difficulty": "easy", "page": 0}),
    (rest.LevelQuery, {"difficulty": "easy", "page_size": 101}),
    (rest.LevelQuery, {"difficulty": "easy", "sort": "x"}),
    (rest.StartSoloGameRequest, {"level_id": "l1", "show_mistakes": True, "user_id": "u1"}),
    (rest.StartSoloGameRequest, {"level_id": "../x", "show_mistakes": True}),
    (rest.SoloMoveRequest, {"move_id": MOVE_ID, "action": {"kind": "set", "cell": 1}}),
    (
        rest.SoloMoveRequest,
        {"move_id": MOVE_ID, "action": {"kind": "clear", "cell": 1}, "elapsed_ms": 5},
    ),
    (rest.CreateRoomRequest, {"mode": "solo", "difficulty": "easy"}),
    (rest.Room, {"game_id": "g1", "join_code": "ABC10O"}),
    (rest.SoloGame, {**GAME, "solution": EMPTY}),
    (rest.SoloGame, {**GAME, "status": "waiting"}),
    (rest.SoloGame, {**GAME, "mistakes": None}),
    (rest.SoloGame, {**HIDDEN_GAME, "mistakes": 1}),
    (rest.SoloGame, {**HIDDEN_GAME, "mistake_limit": 3}),
    (rest.SoloGame, {**HIDDEN_GAME, "board": BOARD}),
]


@pytest.mark.parametrize(("model", "data"), VALID)
def test_valid_body_round_trips(model, data):
    parsed = model.model_validate_json(json.dumps(data))
    assert json.loads(parsed.model_dump_json()) == data


@pytest.mark.parametrize(("model", "data"), INVALID)
def test_invalid_body_is_rejected(model, data):
    with pytest.raises(ValidationError):
        model.model_validate_json(json.dumps(data))


def test_the_real_app_never_loads_the_contract_stubs():
    code = "import sys, app.main; sys.exit('app.contract.routes' in sys.modules)"
    api_dir = Path(__file__).parents[2]
    assert subprocess.run([sys.executable, "-c", code], cwd=api_dir).returncode == 0
