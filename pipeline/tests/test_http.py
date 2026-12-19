from __future__ import annotations

import httpx
import pytest

from collectors.http import BlockedError, FetchError, PoliteClient

ROBOTS = "User-agent: *\nDisallow: /private/\n"


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def make_client(handler, clock: FakeClock | None = None) -> PoliteClient:
    clock = clock or FakeClock()
    return PoliteClient(transport=httpx.MockTransport(handler), clock=clock, sleep=clock.sleep)


def site(routes: dict[str, httpx.Response]):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return routes.get(request.url.path, httpx.Response(404))

    handler.seen = seen  # type: ignore[attr-defined]
    return handler


def test_get_reads_robots_first_and_sends_user_agent() -> None:
    agents = []

    def handler(request: httpx.Request) -> httpx.Response:
        agents.append(request.headers["user-agent"])
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(200, content=b"data")

    with make_client(handler) as client:
        assert client.get("https://example.org/file.xlsx").content == b"data"
    assert agents == ["EhtiyojCollectors/0.1"] * 2


def test_disallowed_path_is_never_requested() -> None:
    handler = site({"/robots.txt": httpx.Response(200, text=ROBOTS)})
    with make_client(handler) as client, pytest.raises(BlockedError):
        client.get("https://example.org/private/x")
    assert handler.seen == ["/robots.txt"]


@pytest.mark.parametrize("status", [401, 403, 429])
def test_block_status_stops(status: int) -> None:
    handler = site(
        {"/robots.txt": httpx.Response(200, text=ROBOTS), "/x": httpx.Response(status)}
    )
    with make_client(handler) as client, pytest.raises(BlockedError) as info:
        client.get("https://example.org/x")
    assert info.value.status == status


def test_robots_server_error_disallows_site() -> None:
    handler = site({"/robots.txt": httpx.Response(503)})
    with make_client(handler) as client, pytest.raises(BlockedError):
        client.get("https://example.org/x")
    assert handler.seen == ["/robots.txt"]


def test_other_error_status_raises_fetch_error() -> None:
    handler = site({"/robots.txt": httpx.Response(404), "/x": httpx.Response(500)})
    with make_client(handler) as client, pytest.raises(FetchError) as info:
        client.get("https://example.org/x")
    assert not isinstance(info.value, BlockedError)


def test_requests_to_one_host_are_spaced() -> None:
    clock = FakeClock()
    handler = site(
        {
            "/robots.txt": httpx.Response(200, text=ROBOTS),
            "/a": httpx.Response(200),
            "/b": httpx.Response(200),
        }
    )
    with make_client(handler, clock) as client:
        client.get("https://example.org/a")
        client.get("https://example.org/b")
    assert clock.slept == [2.5, 2.5]


def test_delay_cannot_go_below_two_seconds() -> None:
    assert PoliteClient(delay_s=0.1).delay_s == 2.0


def test_redirect_target_is_checked_against_robots() -> None:
    handler = site(
        {
            "/robots.txt": httpx.Response(200, text=ROBOTS),
            "/old": httpx.Response(301, headers={"location": "/private/new"}),
        }
    )
    with make_client(handler) as client, pytest.raises(BlockedError):
        client.get("https://example.org/old")
    assert "/private/new" not in handler.seen


class SlowStream(httpx.SyncByteStream):
    """Body that arrives in chunks, each one taking `step` seconds on the fake clock."""

    def __init__(self, clock: FakeClock, chunks: int, step: float) -> None:
        self.clock, self.chunks, self.step = clock, chunks, step

    def __iter__(self):
        for _ in range(self.chunks):
            self.clock.now += self.step
            yield b"x"


def test_slow_body_is_cut_off_at_the_total_timeout() -> None:
    clock = FakeClock()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, stream=SlowStream(clock, chunks=1000, step=10.0))

    with make_client(handler, clock) as client, pytest.raises(FetchError, match="60"):
        client.get("https://example.org/big.xlsx")
    assert clock.now <= 60.0 + 2.5 + 10.0


def test_body_within_the_timeout_is_returned_whole() -> None:
    clock = FakeClock()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, stream=SlowStream(clock, chunks=5, step=1.0))

    with make_client(handler, clock) as client:
        assert client.get("https://example.org/f").content == b"xxxxx"


def test_every_network_step_has_a_timeout() -> None:
    with PoliteClient() as client:
        timeout = client._client.timeout
    assert (timeout.connect, timeout.read, timeout.write, timeout.pool) == (15.0, 60.0, 60.0, 60.0)
    assert client.total_timeout_s == 60.0
