"""The caller's address, when something we can trust states it."""
import ipaddress
import os
from typing import Optional

from starlette.requests import Request


def client_ip(request: Request) -> Optional[str]:
    """Return a key for the caller's address, or None if it cannot be known.

    On Render every request arrives through Cloudflare, which sets
    CF-Connecting-IP to the address that connected to it. X-Forwarded-For is not
    used: Render appends to whatever the caller sent. Without Render there is no
    proxy that we know of, so the address of the connection is used.
    """
    if os.environ.get("RENDER"):  # set by Render in every service
        value = request.headers.get("cf-connecting-ip", "")
    else:
        value = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if address.version == 6:  # one subscriber usually holds a whole /64
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)
