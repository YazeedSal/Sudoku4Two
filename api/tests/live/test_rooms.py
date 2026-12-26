from app.identity import ratelimit
from app.live.rooms import JOIN_CODE_ALPHABET
from tests.live.games import open_room

UNKNOWN = "22222222-2222-2222-2222-222222222222"


async def test_create_and_look_up(pair):
    a, b = pair
    room = await a.create("coop", "medium")
    assert room["mode"] == "coop" and room["difficulty"] == "medium"
    assert room["status"] == "waiting" and room["player_count"] == 1
    assert set(room["join_code"]) <= set(JOIN_CODE_ALPHABET)

    found = await b.client.get(f"/api/rooms/{room['join_code']}")
    assert found.status_code == 200
    # Exactly the contract's fields: no names, no accounts, no puzzle.
    assert found.json() == room
    assert (await a.create())["join_code"] != room["join_code"]


async def test_rooms_need_a_player_and_an_origin(pair, make_client):
    a, _ = pair
    room = await a.create()
    stranger = make_client()
    body = {"mode": "race", "difficulty": "easy"}
    assert (await stranger.post("/api/rooms", json=body)).status_code == 401
    assert (await stranger.get(f"/api/rooms/{room['join_code']}")).status_code == 401
    other_site = await a.client.post(
        "/api/rooms", json=body, headers={"origin": "https://evil.example"}
    )
    assert other_site.status_code == 403


async def test_unknown_and_malformed_codes(pair):
    a, _ = pair
    assert (await a.client.get("/api/rooms/ZZZZZZ")).status_code == 404
    bad = await a.client.get("/api/rooms/abc")
    assert bad.status_code == 422 and "abc" not in bad.text


async def test_an_empty_bank_is_a_clear_error(pair):
    a, _ = pair
    response = await a.client.post("/api/rooms", json={"mode": "race", "difficulty": "expert"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "puzzles" in response.json()["error"]["message"]


async def test_lookups_are_rate_limited(pair):
    a, _ = pair
    for _ in range(ratelimit.ROOM_LOOKUPS_PER_USER.count):
        assert (await a.client.get("/api/rooms/ZZZZZZ")).status_code == 404
    limited = await a.client.get("/api/rooms/ZZZZZZ")
    assert limited.status_code == 429 and "retry-after" in limited.headers


async def test_failed_joins_are_rate_limited(pair):
    a, _ = pair
    for _ in range(ratelimit.FAILED_JOINS_PER_USER.count):
        socket = await a.join(UNKNOWN)
        assert (await socket.expect("error"))["code"] == "not_found"
        assert await socket.closed() == 4404
    room = await a.create()
    socket = await a.join(room["game_id"])
    assert (await socket.expect("error"))["code"] == "rate_limited"
    assert await socket.closed() == 4429


async def test_a_third_player_finds_the_room_full(pair, player):
    game = await open_room(*pair)
    third = await (await player()).join(game.id)
    assert (await third.expect("error"))["code"] == "room_full"
    assert await third.closed() == 4403
    await game.sa.nothing()
    await game.sb.nothing()


async def test_a_second_tab_takes_the_seat_over(pair):
    a, _ = pair
    room = await a.create()
    first = await a.join(room["game_id"])
    joined = await first.expect("joined")
    await first.expect("state")

    second = await a.join(room["game_id"])
    again = await second.expect("joined")
    state = await second.expect("state")
    # The same seat: nobody plays against themselves.
    assert again["you"] == joined["you"] == "p1"
    assert len(state["players"]) == 1
    assert await first.closed() == 4409
    await second.nothing()
    second.send("ready", ready=True)
    assert await second.flush() == []


async def test_names_are_shown_but_no_account_data(pair):
    game = await open_room(*pair)
    joined = game.sb.log[0]
    assert [p["display_name"] for p in joined["players"]] == [game.a.name, game.b.name]
    assert [p["player_id"] for p in joined["players"]] == ["p1", "p2"]
    everything = str(game.sa.log + game.sb.log)
    assert game.a.user_id not in everything and game.b.user_id not in everything
