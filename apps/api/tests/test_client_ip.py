from starlette.requests import Request

from app.config import Settings
from app.deps import client_ip


def make_request(xff: str | None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 1234)})


def test_uses_socket_peer_without_trusted_proxies() -> None:
    assert client_ip(make_request("1.1.1.1"), Settings(trusted_proxy_hops=0)) == "10.0.0.9"


def test_ignores_spoofed_left_entries_behind_cloudfront_and_alb() -> None:
    # Client spoofs 6.6.6.6; CloudFront appends the real viewer, ALB appends CloudFront.
    request = make_request("6.6.6.6, 203.0.113.7, 130.176.0.1")
    assert client_ip(request, Settings(trusted_proxy_hops=2)) == "203.0.113.7"
