"""Per-client rate limit for the API, applied by one ASGI middleware.

Two budgets over a moving minute: every ``/api`` request counts against ``API_LIMIT``, and
``/api/pricing`` requests also count against the smaller ``PRICING_LIMIT``, because each one
starts a pricer process. The counters live in memory: uvicorn runs one worker.
"""

from __future__ import annotations

import ipaddress

from limits import RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

#: The heaviest page, /spreads, sends about 30 requests, so a visitor stays far below this.
API_LIMIT = RateLimitItemPerMinute(300)
PRICING_LIMIT = RateLimitItemPerMinute(60)

#: https://www.cloudflare.com/ips/. Only these may name the visitor in ``CF-Connecting-IP``.
CLOUDFLARE_NETS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "173.245.48.0/20",
        "103.21.244.0/22",
        "103.22.200.0/22",
        "103.31.4.0/22",
        "141.101.64.0/18",
        "108.162.192.0/18",
        "190.93.240.0/20",
        "188.114.96.0/20",
        "197.234.240.0/22",
        "198.41.128.0/17",
        "162.158.0.0/15",
        "104.16.0.0/13",
        "104.24.0.0/14",
        "172.64.0.0/13",
        "131.0.72.0/22",
        "2400:cb00::/32",
        "2606:4700::/32",
        "2803:f800::/32",
        "2405:b500::/32",
        "2405:8100::/32",
        "2a06:98c0::/29",
        "2c0f:f248::/32",
    )
)


def _ip(value: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None


def client_key(request: Request) -> str:
    """Return the visitor's address, one key per IPv6 /64.

    nginx always overwrites ``X-Real-IP`` with the peer it saw. When that peer is Cloudflare,
    ``CF-Connecting-IP`` is the visitor; from anyone else the header is forged and ignored.
    """
    host = request.client.host if request.client else "unknown"
    peer = _ip(request.headers.get("x-real-ip"))
    if peer is None:
        return host
    visitor = None
    if any(peer in net for net in CLOUDFLARE_NETS):
        visitor = _ip(request.headers.get("cf-connecting-ip"))
    addr = visitor or peer
    if addr.version == 6:
        return str(ipaddress.ip_network((addr, 64), strict=False))
    return str(addr)


class RateLimitMiddleware:
    """Answer 429 once a client has used its budget for the last minute."""

    #: Tests share one client address, so the suite switches this off.
    enabled = True

    def __init__(self, app: ASGIApp) -> None:
        """Wrap `app` with an in-memory counter."""
        self.app = app
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer 429 over budget, else pass the request on."""
        if self.enabled and scope["type"] == "http" and self._over_budget(scope):
            response = JSONResponse(
                {"detail": "Too many requests; try again in a minute."},
                status_code=429,
                headers={"Retry-After": "60"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _over_budget(self, scope: Scope) -> bool:
        path = scope["path"]
        if not path.startswith("/api/"):
            return False
        key = client_key(Request(scope))
        if not self._limiter.hit(API_LIMIT, "api", key):
            return True
        return path.startswith("/api/pricing/") and not self._limiter.hit(
            PRICING_LIMIT, "pricing", key
        )
