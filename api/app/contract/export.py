"""Writes openapi.json and live.schema.json: python -m app.contract.export OUT_DIR"""

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import TypeAdapter

from app.contract.common import Difficulty, GameMode, GameStatus
from app.contract.live import LIVE_PATH, ClientMessage, ServerMessage
from app.contract.routes import router


def _clean(node: Any) -> None:
    """Adjusts a schema, in place, so that the generated TypeScript is precise."""
    if isinstance(node, list):
        for item in node:
            _clean(item)
    if not isinstance(node, dict):
        return
    if "in" in node and "schema" in node:  # an OpenAPI parameter
        node["schema"].pop("title", None)
    for name, prop in node.get("properties", {}).items():
        # A title on a property would become a needless named TypeScript type.
        prop.pop("title", None)
        # Tags are always on the wire, even where the model has a default.
        if "const" in prop:
            node["required"] = sorted({*node.get("required", []), name})
    for value in node.values():
        _clean(value)


def openapi_schema() -> dict[str, Any]:
    app = FastAPI(title="Sudoku4Two API", version="1")
    app.include_router(router)
    schema = app.openapi()
    _clean(schema)
    return schema


def live_schema() -> dict[str, Any]:
    roots = {
        "client": ClientMessage,
        "server": ServerMessage,
        # Listed so that they get TypeScript names although no message uses them all.
        "difficulty": Difficulty,
        "game_mode": GameMode,
        "game_status": GameStatus,
    }
    refs, definitions = TypeAdapter.json_schemas(
        [(name, "validation", TypeAdapter(root)) for name, root in roots.items()]
    )
    schema = {
        "title": "LiveContract",
        "description": f"Messages on the WebSocket at {LIVE_PATH}.",
        "type": "object",
        "properties": {name: refs[(name, "validation")] for name in roots},
        "required": list(roots),
        "additionalProperties": False,
        "$defs": definitions["$defs"],
    }
    _clean(schema)
    return schema


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, schema in (("openapi.json", openapi_schema()), ("live.schema.json", live_schema())):
        (out_dir / name).write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
