import json

import pytest
from pydantic import ValidationError

from app.contract.live import client_message, server_message

EMPTY = "0" * 81
NOTES = [0] * 81
TIME = "2026-12-24T12:00:00Z"
MOVE_ID = "3f2b8c1e-9a4d-4f0e-b111-000000000001"
PLAYER = {"player_id": "p1", "display_name": "Guest", "connected": True, "ready": False}
RESULT = {
    "player_id": "p1",
    "outcome": "won",
    "filled_cells": 40,
    "mistakes": 1,
    "duration_ms": 90000,
}
BOARD = {"puzzle": EMPTY, "grid": EMPTY, "notes": NOTES, "wrong_cells": []}
CELL = {"cell": 0, "digit": 5, "notes": 0, "wrong": False}
STATE = {
    "type": "state",
    "seq": 3,
    "status": "active",
    "players": [PLAYER],
    "board": BOARD,
    "mistakes": 0,
    "opponents": [{"player_id": "p2", "filled_cells": 2, "mistakes": 0}],
    "starts_at": TIME,
    "server_time": TIME,
    "elapsed_ms": 1500,
    "results": None,
    "locked_until": None,
    "xp": None,
    "entered_by": None,
    "ready_by": None,
}
COOP_STATE = {**STATE, "opponents": [], "entered_by": ["p1", "p2"] + [None] * 79}


def move(action):
    return {"type": "move", "move_id": MOVE_ID, "action": action}


CLIENT_VALID = [
    {"type": "join", "last_seq": None},
    {"type": "join", "last_seq": 12},
    {"type": "ready", "ready": True},
    move({"kind": "set", "cell": 80, "digit": 9}),
    move({"kind": "clear", "cell": 0}),
    move({"kind": "toggle_note", "cell": 40, "digit": 1}),
    {"type": "cursor", "cell": 17},
    {"type": "cursor", "cell": None},
    {"type": "give_up"},
    {"type": "leave"},
    {"type": "rematch"},
    {"type": "ping", "ping_id": 0},
    {"type": "react", "reaction": "well_played", "cell": None},
    {"type": "react", "reaction": "look_here", "cell": 80},
]

CLIENT_INVALID = [
    {},
    {"type": "nope"},
    {"type": "join"},
    {"type": "join", "last_seq": -1},
    {"type": "ready", "ready": "yes"},
    {"type": "ready", "ready": 1},
    move({"kind": "set", "cell": 81, "digit": 1}),
    move({"kind": "set", "cell": -1, "digit": 1}),
    move({"kind": "set", "cell": 0, "digit": 0}),
    move({"kind": "set", "cell": 0, "digit": 10}),
    move({"kind": "set", "cell": "0", "digit": 1}),
    move({"kind": "set", "cell": 0, "digit": 1.0}),
    move({"kind": "set", "cell": 0, "digit": True}),
    move({"kind": "clear", "cell": 0, "digit": 1}),
    move({"kind": "erase", "cell": 0}),
    {"type": "move", "move_id": "short", "action": {"kind": "clear", "cell": 0}},
    {"type": "move", "action": {"kind": "clear", "cell": 0}},
    {"type": "cursor", "cell": 81},
    {"type": "give_up", "player_id": "p1"},
    {"type": "ping", "ping_id": -1},
    {"type": "leave", "player_id": "p2"},
    {"type": "rematch", "game_id": "g2"},
    # What a client must never send.
    {**move({"kind": "clear", "cell": 0}), "elapsed_ms": 1},
    {**move({"kind": "clear", "cell": 0}), "player_id": "p2"},
    {**move({"kind": "clear", "cell": 0}), "score": 100},
    {**move({"kind": "clear", "cell": 0}), "xp": 100},
    {"type": "react", "reaction": "hello", "cell": None},
    {"type": "react", "reaction": "wow"},
    {"type": "react", "reaction": "wow", "cell": 3},
    {"type": "react", "reaction": "look_here", "cell": None},
    {"type": "react", "reaction": "wow", "cell": None, "text": "hi"},
]

SERVER_VALID = [
    {
        "type": "joined",
        "game_id": "g1",
        "join_code": "ABCD23",
        "mode": "race",
        "difficulty": "easy",
        "you": "p1",
        "players": [PLAYER],
        "quick": False,
    },
    STATE,
    {**STATE, "status": "waiting", "board": None, "starts_at": None, "ready_by": TIME},
    {"type": "reaction", "player_id": "p2", "reaction": "heart", "cell": None},
    {"type": "reaction", "player_id": "p2", "reaction": "look_here", "cell": 4},
    {"type": "reaction_refused", "retry_after_ms": 3000},
    {"type": "match_closed", "reason": "partner_missing"},
    {**STATE, "locked_until": TIME},
    COOP_STATE,
    {"type": "player_quit", "player_id": "p2"},
    {"type": "countdown_cancelled", "ready_by": None},
    {"type": "rematch_requested", "player_id": "p2"},
    {"type": "rematch_ready", "game_id": "g2", "join_code": "ABCD23"},
    {"type": "move_rejected", "move_id": MOVE_ID, "reason": "penalty"},
    {**STATE, "status": "waiting", "board": None, "starts_at": None},
    {**STATE, "status": "finished", "results": [RESULT]},
    {"type": "player_joined", "player": PLAYER},
    {"type": "player_left", "player_id": "p2"},
    {"type": "player_reconnected", "player_id": "p2"},
    {"type": "player_ready", "player_id": "p2", "ready": True},
    {"type": "countdown", "starts_at": TIME, "server_time": TIME},
    {
        "type": "move_accepted",
        "seq": 4,
        "move_id": MOVE_ID,
        "player_id": "p1",
        "changes": [CELL],
        "mistakes": 0,
        "filled_cells": 1,
        "locked_until": None,
    },
    {"type": "move_rejected", "move_id": MOVE_ID, "reason": "given_cell"},
    {"type": "opponent_progress", "player_id": "p2", "filled_cells": 30, "mistakes": 2},
    {"type": "partner_cursor", "player_id": "p2", "cell": 4},
    {"type": "finished", "status": "finished", "results": [RESULT], "xp": None},
    {"type": "error", "code": "not_joined", "message": "Send join first."},
    {"type": "pong", "ping_id": 7, "server_time": TIME},
]

SERVER_INVALID = [
    {"type": "reaction", "player_id": "p2", "reaction": "wow", "cell": 4},
    {"type": "reaction", "player_id": "p2", "reaction": "nice grid", "cell": None},
    {"type": "match_closed", "reason": "blocked"},
    # Who entered what is never told about a race.
    {**STATE, "entered_by": [None] * 81},
    {**COOP_STATE, "status": "waiting", "board": None},
    {**COOP_STATE, "entered_by": [None] * 80},
    {k: v for k, v in STATE.items() if k != "locked_until"},
    {**STATE, "status": "waiting"},
    {**STATE, "status": "countdown"},
    {**STATE, "solution": EMPTY},
    {**STATE, "board": {**BOARD, "solution": EMPTY}},
    {**STATE, "board": {**BOARD, "grid": "0" * 80}},
    {**STATE, "board": {**BOARD, "grid": "0" * 82}},
    {**STATE, "board": {**BOARD, "grid": "." * 81}},
    {**STATE, "board": {**BOARD, "grid": "0" * 81 + "\n"}},
    {**STATE, "board": {**BOARD, "notes": [0] * 80}},
    {**STATE, "board": {**BOARD, "notes": [512] * 81}},
    {**STATE, "opponents": [{"player_id": "p2", "filled_cells": 2, "mistakes": 0, "grid": EMPTY}]},
    {"type": "opponent_progress", "player_id": "p2", "filled_cells": 82, "mistakes": 0},
    {"type": "opponent_progress", "player_id": "p2", "filled_cells": 1, "mistakes": 0, "cell": 1},
    {"type": "countdown", "starts_at": "2026-12-24T12:00:00", "server_time": TIME},
    {"type": "countdown", "starts_at": "2026-12-24T12:00:00+03:00", "server_time": TIME},
    {"type": "move_rejected", "move_id": MOVE_ID, "reason": "because"},
    {"type": "finished", "status": "active", "results": [], "xp": None},
    {
        "type": "finished",
        "status": "finished",
        "results": [{**RESULT, "duration_ms": 1.5}],
        "xp": None,
    },
    {"type": "error", "code": "oops", "message": ""},
]


@pytest.mark.parametrize(
    ("adapter", "message"),
    [(client_message, m) for m in CLIENT_VALID] + [(server_message, m) for m in SERVER_VALID],
)
def test_valid_message_round_trips(adapter, message):
    parsed = adapter.validate_json(json.dumps(message))
    assert json.loads(adapter.dump_json(parsed)) == message
    assert adapter.validate_json(adapter.dump_json(parsed)) == parsed


@pytest.mark.parametrize("message", CLIENT_INVALID)
def test_invalid_client_message_is_rejected(message):
    with pytest.raises(ValidationError):
        client_message.validate_json(json.dumps(message))


@pytest.mark.parametrize("message", SERVER_INVALID)
def test_invalid_server_message_is_rejected(message):
    with pytest.raises(ValidationError):
        server_message.validate_json(json.dumps(message))


def test_every_message_type_has_an_example():
    for adapter, examples in ((client_message, CLIENT_VALID), (server_message, SERVER_VALID)):
        declared = set(adapter.json_schema()["discriminator"]["mapping"])
        assert {m["type"] for m in examples} == declared
