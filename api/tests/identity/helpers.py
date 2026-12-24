PASSWORD = "correct horse battery"
NEW_PASSWORD = "another long password"


def account(username: str = "Ada_1", email: str = "ada@example.com", password: str = PASSWORD):
    return {"username": username, "email": email, "password": password}


async def sign_up(client, **changes):
    response = await client.post("/api/auth/sign-up", json=account(**changes))
    assert response.status_code == 201, response.text
    return response.json()


async def sign_in(client, identifier: str = "Ada_1", password: str = PASSWORD):
    return await client.post(
        "/api/auth/sign-in", json={"identifier": identifier, "password": password}
    )


def cookie(client) -> str | None:
    return client.cookies.get("__Host-session")


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]
