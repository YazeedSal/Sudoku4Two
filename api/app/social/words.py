"""The sentences the server itself writes about friends (web/src/social/words.ts has the same)."""


def invite_text(name: str, mode: str, difficulty: str) -> str:
    game = "a race" if mode == "race" else "a co-op game"
    return f"{name} invites you to {game}, {difficulty}."
