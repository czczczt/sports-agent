import ipaddress
import time
from collections import defaultdict, deque
from collections.abc import Iterable
from urllib.parse import urlsplit

from fastapi import Request


def origin_of(url: str) -> str | None:
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


def build_allowed_origins(frontend_base_url: str, extra: str) -> frozenset[str]:
    candidates = [frontend_base_url, *extra.split(",")]
    return frozenset(origin for item in candidates if item.strip() and (origin := origin_of(item)))


def is_origin_allowed(headers, allowed: frozenset[str]) -> bool:
    """Пустой Origin и Referer пропускаются (не браузерные клиенты); иначе источник обязан быть в списке."""
    origin = headers.get("origin")
    if origin is not None:
        return origin.strip().lower() in allowed
    referer = headers.get("referer")
    if referer:
        return origin_of(referer) in allowed
    return True


def parse_networks(value: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(ipaddress.ip_network(item.strip(), strict=False) for item in value.split(",") if item.strip())


def _in_networks(address: str, networks: Iterable[ipaddress.IPv4Network | ipaddress.IPv6Network]) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in networks)


def client_ip(request: Request, trusted: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> str:
    """X-Forwarded-For учитывается только если соединение пришло от доверенного прокси."""
    peer = request.client.host if request.client else "unknown"
    if not trusted or not _in_networks(peer, trusted):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    for hop in reversed([item.strip() for item in forwarded.split(",") if item.strip()]):
        if not _in_networks(hop, trusted):
            return hop
    return peer


class FailureRateLimiter:
    """Скользящее окно неудачных попыток по ключу, в памяти процесса (api запускается одним процессом uvicorn)."""

    def __init__(self, max_failures: int, window_seconds: int, clock=time.monotonic):
        self._max = max_failures
        self._window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str) -> deque[float]:
        bucket = self._failures[key]
        cutoff = self._clock() - self._window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            self._failures.pop(key, None)
        return bucket

    def retry_after(self, key: str) -> int:
        bucket = self._prune(key)
        if len(bucket) < self._max:
            return 0
        return max(1, int(bucket[0] + self._window - self._clock()) + 1)

    def record_failure(self, key: str) -> None:
        self._prune(key)
        self._failures[key].append(self._clock())

    def reset(self) -> None:
        self._failures.clear()
