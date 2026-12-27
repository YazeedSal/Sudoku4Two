"""Adding, listing and removing a device, and which addresses are refused."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.push import guard, keys
from app.push.routes import channel
from app.push.subscriptions import PER_ACCOUNT
from tests.identity.helpers import error, sign_in, sign_up

REAL = (
    "https://fcm.googleapis.com/fcm/send/abc:def",
    "https://updates.push.services.mozilla.com/wpush/v2/gAAA",
    "https://wns2-par02p.notify.windows.com/w/?token=abc%2f",
    "https://web.push.apple.com/QOabc",
    "https://fcm.googleapis.com:443/wp/x",
)
FORGED = (
    "http://fcm.googleapis.com/x",
    "https://127.0.0.1/x",
    "https://localhost/x",
    "https://[::1]/x",
    "https://10.0.0.5/x",
    "https://169.254.169.254/latest/meta-data",
    "https://example.com/x",
    "https://fcm.googleapis.com.example.com/x",
    "https://evilfcm.googleapis.com/x",
    "https://push.apple.com.evil.test/x",
    "https://.push.apple.com/x",
    "https://fcm.googleapis.com:8000/x",
    "https://fcm.googleapis.com@127.0.0.1/x",
    "https://127.0.0.1\\@fcm.googleapis.com/x",
    "https://127.0.0.1#@fcm.googleapis.com/x",
    "https://user@fcm.googleapis.com/x",
    "https://fcm.googleapis.com./x",
    "https://fcm.googleapis.com/x y",
    "https://fcm。googleapis.com/x",
    "file:///etc/passwd",
    "ftp://fcm.googleapis.com/x",
    "https:///x",
)


@pytest.mark.parametrize("endpoint", REAL)
def test_real_push_services_are_accepted(endpoint):
    assert guard.PushServiceOnly().allows(endpoint)


@pytest.mark.parametrize("endpoint", FORGED)
def test_other_addresses_are_not(endpoint):
    assert not guard.PushServiceOnly().allows(endpoint)


@pytest.mark.parametrize(
    "addresses",
    [
        ["127.0.0.1"],
        ["10.1.2.3"],
        ["192.168.0.1"],
        ["172.16.0.1"],
        ["169.254.169.254"],
        ["100.64.0.1"],
        ["0.0.0.0"],
        ["::1"],
        ["fe80::1%eth0"],
        ["fd00::1"],
        ["::ffff:127.0.0.1"],
        ["224.0.0.1"],
        ["142.250.1.95", "127.0.0.1"],
        [],
    ],
)
async def test_a_name_that_leads_inward_is_not_called(addresses):
    async def resolve(host):
        return addresses

    assert not await guard.PushServiceOnly(resolve).reachable(REAL[0])


async def test_a_name_that_leads_outward_is_called():
    async def resolve(host):
        assert host == "fcm.googleapis.com"
        return ["142.250.1.95", "2a00:1450:4001::5f"]

    assert await guard.PushServiceOnly(resolve).reachable(REAL[0])


@pytest.mark.parametrize("endpoint", FORGED[:8])
async def test_the_api_refuses_forged_addresses(client, browser, sql, endpoint, monkeypatch):
    await sign_up(client)
    body = browser("x").subscription() | {"endpoint": endpoint}
    monkeypatch.setattr(channel(), "policy", guard.PushServiceOnly())
    response = await client.post("/api/push/subscriptions", json=body)
    assert error(response) == (422, "push_endpoint_refused")
    assert await sql("SELECT 1 FROM push_subscriptions") == []


async def test_keys_must_be_usable(client, browser):
    await sign_up(client)
    body = browser("x").subscription()
    body["keys"]["p256dh"] = keys.b64(b"\x04" + b"\x01" * 64)
    response = await client.post("/api/push/subscriptions", json=body)
    assert error(response) == (422, "push_endpoint_refused")
    body["keys"] = {"p256dh": "short", "auth": "short"}
    response = await client.post("/api/push/subscriptions", json=body)
    assert error(response) == (422, "validation_error")


async def test_add_list_replace_and_remove(client, make_client, browser):
    await sign_up(client)
    first, second = browser("first"), browser("second")
    await first.subscribe(client)
    await first.subscribe(client)
    listed = (await client.get("/api/push")).json()
    assert listed["available"] and [s["endpoint"] for s in listed["subscriptions"]] == [
        first.endpoint
    ]
    # One browser has one address.
    await second.subscribe(client, replaces=first.endpoint)
    listed = (await client.get("/api/push")).json()["subscriptions"]
    assert [s["endpoint"] for s in listed] == [second.endpoint]
    # Only one's own can be replaced or removed.
    other = make_client(ip="198.51.100.7")
    await sign_up(other, username="bob", email="bob@example.com")
    response = await other.post(
        "/api/push/subscriptions", json=browser("third").subscription(second.endpoint)
    )
    assert error(response) == (404, "not_found")
    remove = "/api/push/subscriptions/remove"
    await other.post(remove, json={"endpoint": second.endpoint})
    assert len((await client.get("/api/push")).json()["subscriptions"]) == 1
    await client.post(remove, json={"endpoint": second.endpoint})
    assert (await client.get("/api/push")).json()["subscriptions"] == []


async def test_a_few_devices_per_account(client, make_client, browser):
    await sign_up(client)
    await browser("0").subscribe(client)
    for number in range(1, PER_ACCOUNT + 2):
        device = make_client(ip=f"198.51.100.{number}")
        assert (await sign_in(device)).status_code == 200
        await browser(str(number)).subscribe(device)
    listed = (await client.get("/api/push")).json()["subscriptions"]
    assert len(listed) == PER_ACCOUNT
    assert not any(s["endpoint"].endswith(("/0", "/1")) for s in listed)


async def test_guests_and_visitors_may_not(client, browser):
    body = browser("x").subscription()
    assert error(await client.post("/api/push/subscriptions", json=body)) == (401, "unauthorized")
    await client.post("/api/auth/guest")
    assert error(await client.post("/api/push/subscriptions", json=body)) == (403, "forbidden")
    assert error(await client.get("/api/push")) == (403, "forbidden")
    assert error(await client.get("/api/notifications/settings")) == (403, "forbidden")


async def test_adding_is_limited(client, browser):
    await sign_up(client)
    device = browser("x")
    for _ in range(20):
        await device.subscribe(client)
    response = await client.post("/api/push/subscriptions", json=device.subscription())
    assert error(response) == (429, "rate_limited")


def test_the_settings_are_checked():
    good = keys.new_private_key()
    assert Settings(vapid_private_key=good).vapid_private_key.get_secret_value() == good
    for wrong in ({"vapid_private_key": "nonsense"}, {"vapid_subject": "someone@example.com"}):
        with pytest.raises(ValidationError) as caught:
            Settings(**wrong)
        assert "nonsense" not in str(caught.value)
