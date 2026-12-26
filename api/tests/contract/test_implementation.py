"""The real routes against the contract. Contract routes that are not built yet are skipped."""

from app.contract.export import _clean, openapi_schema
from app.main import app

CONTRACT = openapi_schema()
REAL = app.openapi()
_clean(REAL)

# Real routes that are deliberately not part of the contract.
OUTSIDE_CONTRACT = {("/api/health", "get")}


def operations(schema):
    return {
        (path, method): operation
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
        if path.startswith("/api/")
    }


def resolve(schema, node):
    """The node with every $ref replaced by what it points to, without the wording."""
    if isinstance(node, list):
        return [resolve(schema, item) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = node["$ref"].removeprefix("#/components/schemas/")
        return resolve(schema, schema["components"]["schemas"][name])
    return {
        key: resolve(schema, value)
        for key, value in node.items()
        if key not in ("title", "description")
    }


def shape(schema, operation):
    return {
        "operationId": operation["operationId"],
        "parameters": resolve(schema, operation.get("parameters", [])),
        "body": resolve(schema, operation.get("requestBody", {}).get("content", {})),
        "responses": {
            status: resolve(schema, response.get("content", {}))
            for status, response in operation["responses"].items()
        },
    }


def test_every_real_route_is_in_the_contract():
    assert set(operations(REAL)) - set(operations(CONTRACT)) == OUTSIDE_CONTRACT


def test_built_routes_match_the_contract():
    contract, real = operations(CONTRACT), operations(REAL)
    built = set(real) & set(contract)
    assert built
    for key in sorted(built):
        assert shape(REAL, real[key]) == shape(CONTRACT, contract[key]), key


def test_all_identity_routes_are_built():
    wanted = {key for key in operations(CONTRACT) if key[0].startswith("/api/auth/")}
    assert wanted <= set(operations(REAL))


def test_all_solo_routes_are_built():
    prefixes = ("/api/levels", "/api/games")
    wanted = {key for key in operations(CONTRACT) if key[0].startswith(prefixes)}
    assert wanted <= set(operations(REAL))


def test_all_profile_routes_are_built():
    wanted = {key for key in operations(CONTRACT) if key[0].startswith("/api/me/")}
    assert wanted and wanted <= set(operations(REAL))


def test_all_room_routes_are_built():
    prefixes = ("/api/rooms", "/api/match")
    wanted = {key for key in operations(CONTRACT) if key[0].startswith(prefixes)}
    assert wanted and wanted <= set(operations(REAL))


def test_all_tournament_routes_are_built():
    wanted = {key for key in operations(CONTRACT) if key[0].startswith("/api/tournaments")}
    assert wanted and wanted <= set(operations(REAL))


def test_all_social_routes_are_built():
    prefixes = ("/api/social", "/api/leaderboard")
    wanted = {key for key in operations(CONTRACT) if key[0].startswith(prefixes)}
    assert len(wanted) == 17 and wanted <= set(operations(REAL))
