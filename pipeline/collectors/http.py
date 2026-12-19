"""HTTP client for open data: identifies itself, obeys robots.txt and paces requests per host.

A site that answers with a block status (401, 403, 429) stops the run instead of being retried
around. Redirects are followed one hop at a time, so every target is checked against its own
robots.txt.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx
from protego import Protego

log = logging.getLogger(__name__)

USER_AGENT = "EhtiyojCollectors/0.1"
MIN_DELAY_S = 2.0
DEFAULT_DELAY_S = 2.5
# Upper bound for one request, body included; connect, read and write steps each get the same.
TIMEOUT_S = 60.0
CONNECT_TIMEOUT_S = 15.0
MAX_REDIRECTS = 5
BLOCK_STATUS_CODES = frozenset({401, 403, 429})


class FetchError(RuntimeError):
    """A request was refused by robots.txt, blocked by the site or failed."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class BlockedError(FetchError):
    """The site refused access (401, 403, 429) or robots.txt disallows the URL."""


class PoliteClient:
    def __init__(
        self,
        *,
        delay_s: float = DEFAULT_DELAY_S,
        total_timeout_s: float = TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.delay_s = max(delay_s, MIN_DELAY_S)
        self.total_timeout_s = total_timeout_s
        self._clock = clock
        self._sleep = sleep
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, Protego | None] = {}
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.close()

    def _wait_turn(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            remaining = self.delay_s - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[host] = self._clock()

    def _raw_get(self, url: str) -> httpx.Response:
        """One GET whose whole exchange, body included, must finish within total_timeout_s.

        httpx timeouts apply to each connect/read step; a server that keeps sending small chunks
        would never trip them, so the body is read in chunks against an overall deadline.
        """
        self._wait_turn(urlsplit(url).netloc)
        log.info("GET %s", url)
        started = self._clock()
        try:
            with self._client.stream("GET", url) as response:
                chunks = []
                for chunk in response.iter_bytes():
                    chunks.append(chunk)
                    if self._clock() - started > self.total_timeout_s:
                        raise FetchError(f"{url}: no complete answer in {self.total_timeout_s} s")
                return httpx.Response(
                    response.status_code,
                    headers=response.headers,
                    content=b"".join(chunks),
                    request=response.request,
                )
        except httpx.HTTPError as exc:
            raise FetchError(f"{url}: {exc}") from exc

    def _follow(self, url: str, check_robots: bool) -> httpx.Response:
        for _ in range(MAX_REDIRECTS + 1):
            if check_robots and not self.allowed(url):
                raise BlockedError(f"{url} is disallowed by robots.txt")
            response = self._raw_get(url)
            location = response.headers.get("location")
            if not response.is_redirect or not location:
                return response
            url = urljoin(url, location)
        raise FetchError(f"{url}: more than {MAX_REDIRECTS} redirects")

    def _rules(self, url: str) -> Protego | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            response = self._follow(f"{origin}/robots.txt", check_robots=False)
            status = response.status_code
            if status in BLOCK_STATUS_CODES:
                raise BlockedError(f"{origin}/robots.txt answered {status}", status)
            if 200 <= status < 300:
                self._robots[origin] = Protego.parse(response.text)
            elif 400 <= status < 500:
                # A missing robots.txt places no restriction.
                self._robots[origin] = None
            else:
                # RFC 9309, 2.3.1.4: an unreachable robots.txt disallows the whole site.
                raise BlockedError(f"{origin}/robots.txt answered {status}", status)
        return self._robots[origin]

    def allowed(self, url: str) -> bool:
        rules = self._rules(url)
        return rules is None or rules.can_fetch(url, USER_AGENT)

    def get(self, url: str) -> httpx.Response:
        response = self._follow(url, check_robots=True)
        status = response.status_code
        if status in BLOCK_STATUS_CODES:
            raise BlockedError(f"{url} answered {status}; the site refuses access", status)
        if status != 200:
            raise FetchError(f"{url} answered {status}", status)
        return response
