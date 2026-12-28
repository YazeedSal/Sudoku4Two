"""Display names for guests."""

import re
import secrets

ADJECTIVES = (
    "Amber Bright Calm Clever Cosmic Crimson Curious Daring Eager Gentle Golden Happy "
    "Jolly Keen Lively Lucky Mellow Nimble Patient Quick Quiet Sharp Silver Sunny Swift Witty"
).split()
ANIMALS = (
    "Badger Beaver Bison Camel Dolphin Falcon Ferret Gazelle Gecko Heron Ibex Koala Lemur "
    "Lynx Otter Owl Panda Penguin Puffin Raven Robin Seal Stork Tiger Turtle Wombat"
).split()


_GUEST_NAME = re.compile(rf"({'|'.join(ADJECTIVES)}) ({'|'.join(ANIMALS)}) [0-9]{{4}}")


def guest_name() -> str:
    number = 1000 + secrets.randbelow(9000)
    return f"{secrets.choice(ADJECTIVES)} {secrets.choice(ANIMALS)} {number}"


def is_guest_name(name: str) -> bool:
    """Whether the name was given, and not chosen by the player."""
    return _GUEST_NAME.fullmatch(name) is not None
