import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contract import match, offline, rest, stats

EMPTY = "0" * 81
TIME = "2026-12-24T12:00:00Z"
MOVE_ID = "move-0001"
RESULT_ID = "0f9b3c1a-2d4e-4f60-8a7b-1c2d3e4f5a6b"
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
    "hints_used": 0,
    "started_at": TIME,
    "result": None,
    "xp": None,
}
HINT_STEP = {
    "technique": "pointing",
    "name": "Pointing",
    "where": "Look at box 1.",
    "why": "In box 1, 5 can only go in row 2.",
    "action": "So rule out 5 in row 2 column 7.",
    "area": [0, 1, 2],
    "cells": [9, 10],
    "remove": [{"cell": 15, "digit": 5}],
    "place": None,
}
HINT = {"kind": "logic", "seq": 0, "grid": "0" * 81, "hints_used": 1, "steps": [HINT_STEP]}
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

XP = {
    "amount": 25,
    "parts": [{"kind": "solved", "xp": 20}, {"kind": "no_mistakes", "xp": 5}],
    "level_before": 1,
    "level_after": 2,
}
STATS_OF_ONE = {
    "difficulty": "easy",
    "finished": 0,
    "levels_completed": 0,
    "best_time_ms": None,
    "average_time_ms": None,
}

VALID = [
    (rest.SoloGame, {**GAME, "status": "finished", "result": RESULT, "xp": XP}),
    (
        stats.PlayerStats,
        {
            "xp": 0,
            "level": 1,
            "level_xp": 0,
            "level_xp_needed": 50,
            "current_streak": 0,
            "longest_streak": 0,
            "difficulties": [STATS_OF_ONE] * 4,
            "games_finished": 0,
            "games_failed": 0,
            "games_abandoned": 0,
            "play_time_ms": 0,
            "races_won": 0,
            "races_lost": 0,
            "coop_solved": 0,
        },
    ),
    (
        stats.GameHistoryPage,
        {
            "items": [
                {
                    "game_id": "g1",
                    "kind": "solo",
                    "outcome": None,
                    "level_id": "l1",
                    "number": 1,
                    "difficulty": "easy",
                    "status": "abandoned",
                    "elapsed_ms": 5,
                    "offline": False,
                    "ended_at": TIME,
                    "xp": None,
                }
            ],
            "page": 1,
            "page_size": 20,
            "total": 1,
        },
    ),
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
    (rest.SoloGame, {**GAME, "hints_used": 2}),
    (rest.SoloHint, HINT),
    # Completed with hints only: no best time.
    (rest.LevelSummary, {**LEVEL, "completed": True}),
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
            "xp": None,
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
    (match.QuickMatchRequest, {"search_id": MOVE_ID, "mode": "coop", "difficulty": "hard"}),
    (offline.OfflineDownloadRequest, {"difficulty": "easy", "count": 10, "exclude": ["l1"]}),
    (
        offline.OfflineLevels,
        {
            "levels": [
                {
                    "ticket": "t1",
                    "level_id": "l1",
                    "difficulty": "easy",
                    "number": 1,
                    "puzzle": EMPTY,
                }
            ],
        },
    ),
    (
        offline.OfflineResultRequest,
        {"ticket": "t1", "result_id": RESULT_ID, "grid": "1" * 81},
    ),
    (
        offline.OfflineResult,
        {"result_id": RESULT_ID, "game_id": "g1", "xp": XP},
    ),
    (match.QuickMatchStatus, {"status": "waiting", "game_id": None, "elsewhere": ["medium"]}),
    (match.QuickMatchStatus, {"status": "matched", "game_id": "g1", "elsewhere": []}),
    (match.CancelQuickMatchRequest, {"search_id": MOVE_ID}),
    (
        rest.ErrorResponse,
        {"error": {"code": "game_paused", "message": "Paused.", "fields": []}},
    ),
]

INVALID = [
    (offline.OfflineDownloadRequest, {"difficulty": "easy", "count": 21, "exclude": []}),
    (offline.OfflineResultRequest, {"ticket": "t1", "result_id": "1", "grid": "1" * 81}),
    (
        offline.OfflineResultRequest,
        {"ticket": "t1", "result_id": RESULT_ID, "grid": "1" * 81, "elapsed_ms": 1},
    ),
    (
        offline.OfflineLevels,
        {
            "levels": [
                {
                    "ticket": "t1",
                    "level_id": "l1",
                    "difficulty": "easy",
                    "number": 1,
                    "puzzle": EMPTY,
                    "solution": EMPTY,
                }
            ],
        },
    ),
    (match.QuickMatchRequest, {"search_id": "short", "mode": "race", "difficulty": "easy"}),
    (match.QuickMatchRequest, {"search_id": MOVE_ID, "mode": "solo", "difficulty": "easy"}),
    (match.QuickMatchStatus, {"status": "waiting", "game_id": None}),
    (rest.SoloGame, {**GAME, "xp": XP}),
    (rest.SoloGame, {**GAME, "status": "finished", "xp": {**XP, "amount": 26}}),
    (rest.SoloGame, {**GAME, "status": "finished", "xp": {**XP, "level_after": 0}}),
    (stats.GameHistoryQuery, {"page_size": 101}),
    (rest.LevelSummary, {**LEVEL, "best_time_ms": 5}),
    (rest.SoloGame, {**HIDDEN_GAME, "hints_used": 1}),
    (rest.SoloHint, {**HINT, "steps": []}),
    (rest.SoloHint, {**HINT, "solution": "1" * 81}),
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
