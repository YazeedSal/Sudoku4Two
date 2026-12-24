"""Guarantees checked on the generated schemas, which is what other code is built from."""

import pytest

from app.contract.export import live_schema, openapi_schema

LIVE = live_schema()
OPENAPI = openapi_schema()


def reachable(schema, root):
    """Every schema object that can appear inside `root`, following $ref."""
    seen, queue = set(), [root]
    while queue:
        node = queue.pop()
        if isinstance(node, list):
            queue.extend(node)
        elif isinstance(node, dict):
            yield node
            queue.extend(v for k, v in node.items() if k != "discriminator")
            ref = node.get("$ref")
            if ref and ref not in seen:
                seen.add(ref)
                target = schema
                for part in ref.removeprefix("#/").split("/"):
                    target = target[part]
                queue.append(target)


def property_names(nodes):
    return {name for node in nodes for name in node.get("properties", {})}


def operations():
    return [op for path in OPENAPI["paths"].values() for op in path.values()]


SERVER_TO_CLIENT = [(LIVE, LIVE["properties"]["server"])] + [
    (OPENAPI, response) for op in operations() for response in op["responses"].values()
]
CLIENT_TO_SERVER = [(LIVE, LIVE["properties"]["client"])] + [
    (OPENAPI, op[key]) for op in operations() for key in ("requestBody", "parameters") if key in op
]


def test_the_walk_reaches_nested_types():
    names = property_names(reachable(LIVE, LIVE["properties"]["server"]))
    assert {"puzzle", "grid", "wrong_cells", "outcome"} <= names


def test_no_solution_is_ever_sent():
    for schema, root in SERVER_TO_CLIENT:
        nodes = list(reachable(schema, root))
        assert not [n for n in property_names(nodes) if "solution" in n.lower()]
        # A closed object cannot carry an undeclared solution either.
        assert all(n.get("additionalProperties") is False for n in nodes if "properties" in n)


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("OpponentProgress", {"type", "player_id", "filled_cells", "mistakes"}),
        ("Progress", {"player_id", "filled_cells", "mistakes"}),
    ],
)
def test_race_progress_carries_only_counts(name, allowed):
    definition = LIVE["$defs"][name]
    assert set(definition["properties"]) == allowed
    assert definition["additionalProperties"] is False


def test_opponents_in_the_snapshot_are_progress_only():
    opponents = LIVE["$defs"]["State"]["properties"]["opponents"]
    assert opponents["items"] == {"$ref": "#/$defs/Progress"}


def test_clients_never_send_identity_time_or_score():
    forbidden = {
        "elapsed_ms",
        "duration_ms",
        "started_at",
        "server_time",
        "score",
        "xp",
        "player_id",
        "you",
        "user_id",
        "display_name",
    }
    for schema, root in CLIENT_TO_SERVER:
        assert not property_names(reachable(schema, root)) & forbidden


def test_message_tags_are_required():
    for definition in LIVE["$defs"].values():
        for name, prop in definition.get("properties", {}).items():
            if "const" in prop:
                assert name in definition["required"]
