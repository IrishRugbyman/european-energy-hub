"""The rate limit: who a request is counted against, and that the budget is enforced."""

from __future__ import annotations

import pytest
from app import ratelimit
from app.ratelimit import RateLimitMiddleware, client_key
from limits import RateLimitItemPerMinute
from starlette.requests import Request

CLOUDFLARE = "104.22.72.33"


def _request(**headers: str) -> Request:
    raw = [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": ("127.0.0.1", 1), "path": "/api/x"})


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"x_real_ip": CLOUDFLARE, "cf_connecting_ip": "203.0.113.7"}, "203.0.113.7"),
        ({"x_real_ip": "198.51.100.4", "cf_connecting_ip": "203.0.113.7"}, "198.51.100.4"),
        ({"x_real_ip": CLOUDFLARE, "cf_connecting_ip": "nonsense"}, CLOUDFLARE),
        ({"x_real_ip": CLOUDFLARE}, CLOUDFLARE),
        ({"cf_connecting_ip": "203.0.113.7"}, "127.0.0.1"),
        ({}, "127.0.0.1"),
        ({"x_real_ip": CLOUDFLARE, "cf_connecting_ip": "2001:db8:1:2::9"}, "2001:db8:1:2::/64"),
    ],
)
def test_client_key_trusts_the_visitor_header_only_from_cloudflare(headers, expected):
    assert client_key(_request(**headers)) == expected


@pytest.fixture()
def limited(client, monkeypatch):
    """The real app with the limit on, small budgets, and an address no other test uses."""
    monkeypatch.setattr(RateLimitMiddleware, "enabled", True)
    monkeypatch.setattr(ratelimit, "API_LIMIT", RateLimitItemPerMinute(4))
    monkeypatch.setattr(ratelimit, "PRICING_LIMIT", RateLimitItemPerMinute(2))
    return client


def test_api_answers_429_past_the_budget_and_leaves_other_visitors_alone(limited):
    first, second = {"X-Real-IP": "198.51.100.10"}, {"X-Real-IP": "198.51.100.11"}
    codes = [limited.get("/api/meta", headers=first).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 200, 429]
    assert limited.get("/api/meta", headers=first).headers["Retry-After"] == "60"
    assert limited.get("/api/meta", headers=second).status_code == 200


def test_pricing_has_its_own_smaller_budget(limited):
    who = {"X-Real-IP": "198.51.100.12"}
    codes = [
        limited.post("/api/pricing/price", json={"T": 0}, headers=who).status_code for _ in range(3)
    ]
    assert codes == [422, 422, 429]
    assert limited.get("/api/meta", headers=who).status_code == 200
