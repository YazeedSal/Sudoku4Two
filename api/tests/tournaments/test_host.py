from app.identity.ratelimit import rate_limiter


async def test_only_accounts_host(make_player):
    guest = await make_player(account=False)
    body = {"name": "x", "difficulty": "easy", "length_minutes": 60, "starts_at": None}
    assert (await guest.post("", body, status=403))["error"]["code"] == "forbidden"


async def test_length_and_start_are_checked(make_player):
    host = await make_player()
    base = {"name": "x", "difficulty": "easy", "length_minutes": 60, "starts_at": None}
    for changes in (
        {"length_minutes": 9},
        {"length_minutes": 121},
        {"starts_at": "2026-12-26T11:00:00Z"},
        {"starts_at": "2027-01-26T12:00:00Z"},
        {"name": ""},
    ):
        await host.post("", {**base, **changes}, status=422)


async def test_start_early_and_cancel(make_player, frozen_clock):
    host = await make_player()
    other = await make_player()
    tournament = await host.create(starts_at="2026-12-27T12:00:00Z", length_minutes=30)
    path = f"/{tournament['tournament_id']}"
    await other.post(path + "/start", status=404)
    await other.join(tournament)
    await other.post(path + "/start", status=403)
    await other.post(path + "/cancel", status=403)
    started = await host.post(path + "/start")
    assert started["starts_at"] == "2026-12-26T12:00:10Z"
    assert started["ends_at"] == "2026-12-26T12:30:10Z"
    frozen_clock.advance(seconds=5)
    assert (await host.post(path + "/start"))["starts_at"] == started["starts_at"]
    frozen_clock.advance(seconds=5)
    refused = await host.post(path + "/cancel", status=409)
    assert refused["error"]["code"] == "tournament_started"

    second = await host.create()
    cancelled = await host.post(f"/{second['tournament_id']}/cancel")
    assert cancelled["status"] == "cancelled"
    assert (await host.post(f"/{second['tournament_id']}/cancel"))["status"] == "cancelled"
    await host.post(f"/{second['tournament_id']}/start", status=409)
    await other.join(second, status=409)
    await other.get(f"/by-code/{second['join_code']}", status=404)


async def test_how_many_one_host_may_have(make_player):
    host = await make_player()
    made = [await host.create() for _ in range(3)]
    body = {"name": "x", "difficulty": "easy", "length_minutes": 60, "starts_at": None}
    assert (await host.post("", body, status=409))["error"]["code"] == "limit_reached"
    await host.post(f"/{made[0]['tournament_id']}/cancel")
    await host.create()


async def test_join_codes_cannot_be_guessed(make_player):
    host = await make_player()
    guest = await make_player(account=False)
    tournament = await host.create()
    found = await guest.get(f"/by-code/{tournament['join_code']}")
    assert found["tournament_id"] == tournament["tournament_id"]
    assert found["join_code"] is None and not found["joined"]
    wrong = "AAAAAA" if tournament["join_code"] != "AAAAAA" else "BBBBBB"
    rate_limiter.reset()
    for _ in range(30):
        await guest.join(tournament, status=404, code=wrong)
    await guest.join(tournament, status=429, code=wrong)
    # Used up: the right code is not told apart either.
    await guest.join(tournament, status=429)


async def test_the_list(make_player):
    host = await make_player()
    other = await make_player()
    tournament = await host.create()
    assert [t["tournament_id"] for t in (await host.get(""))["items"]] == [
        tournament["tournament_id"]
    ]
    assert (await other.get(""))["items"] == []
