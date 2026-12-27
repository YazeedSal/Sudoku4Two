"""Which addresses the server is willing to call.

The address of a subscription comes from a browser, or from somebody pretending to be one,
and the server sends requests to it. Only the push services of the browsers are accepted,
over https, and only while their names lead to public addresses. The certificate check of
https then makes sure that whoever answers really is that service.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

import httpx

# Chrome and most others, Firefox, Edge, Safari.
HOSTS = ("fcm.googleapis.com",)
HOST_SUFFIXES = (".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")

type Resolver = Callable[[str], Awaitable[list[str]]]


async def resolve(host: str) -> list[str]:
    found = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return [entry[4][0] for entry in found]


def public(address: str) -> bool:
    try:
        parsed = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if parsed.version == 6 and parsed.ipv4_mapped:
        parsed = parsed.ipv4_mapped
    return parsed.is_global and not parsed.is_multicast


class PushServiceOnly:
    """The only policy used in production. Tests put their own in its place in the code:
    there is deliberately no setting that loosens it."""

    def __init__(self, resolver: Resolver = resolve) -> None:
        self.resolver = resolver

    def allows(self, endpoint: str) -> bool:
        """What can be told from the address alone."""
        # Nothing that two URL parsers could read differently.
        if not endpoint.isascii() or any(c <= " " or c in '\\#"<>' for c in endpoint):
            return False
        try:
            parts = urlsplit(endpoint)
            port = parts.port
            sent_to = httpx.URL(endpoint).host
        except (ValueError, httpx.InvalidURL):
            return False
        host = parts.hostname
        if parts.scheme != "https" or port not in (None, 443) or "@" in parts.netloc or not host:
            return False
        if sent_to != host:
            return False
        return host in HOSTS or (
            host.endswith(HOST_SUFFIXES) and all(label for label in host.split("."))
        )

    async def reachable(self, endpoint: str) -> bool:
        """Asked just before sending: the name must lead to public addresses only."""
        if not self.allows(endpoint):
            return False
        addresses = await self.resolver(urlsplit(endpoint).hostname)
        return bool(addresses) and all(public(address) for address in addresses)
