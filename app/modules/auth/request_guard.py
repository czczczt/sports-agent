import ipaddress
import time
from collections import deque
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


def _bucket_ip(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return value
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return value


def client_ip(request: Request, trusted: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> str:
    """X-Forwarded-For учитывается только если соединение пришло от доверенного прокси."""
    peer = request.client.host if request.client else "unknown"
    if not trusted or not _in_networks(peer, trusted):
        return _bucket_ip(peer)
    forwarded = request.headers.get("x-forwarded-for", "")
    for hop in reversed([item.strip() for item in forwarded.split(",") if item.strip()]):
        if not _in_networks(hop, trusted):
            return _bucket_ip(hop)
    return _bucket_ip(peer)


class FailureRateLimiter:
    """Скользящее окно попыток входа по ключу, в памяти процесса (api запускается одним процессом uvicorn)."""

    def __init__(self, max_failures: int, window_seconds: int, clock=time.monotonic, max_keys: int = 10_000):
        self._max = max_failures
        self._window = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._failures: dict[str, deque[float]] = {}

    def _prune(self, key: str) -> deque[float]:
        bucket = self._failures.get(key)
        if bucket is None:
            return deque()
        cutoff = self._clock() - self._window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            del self._failures[key]
        return bucket

    def _make_room(self) -> None:
        if len(self._failures) < self._max_keys:
            return
        for key in list(self._failures):
            self._prune(key)
        while len(self._failures) >= self._max_keys:
            del self._failures[next(iter(self._failures))]

    def retry_after(self, key: str) -> int:
        bucket = self._prune(key)
        if len(bucket) < self._max:
            return 0
        return max(1, int(bucket[0] + self._window - self._clock()) + 1)

    def acquire(self, key: str) -> int:
        """Атомарно резервирует попытку до первого await; возвращает Retry-After при превышении лимита, иначе 0."""
        wait = self.retry_after(key)
        if wait:
            return wait
        if key not in self._failures:
            self._make_room()
            self._failures[key] = deque()
        self._failures[key].append(self._clock())
        return 0

    def release(self, key: str) -> None:
        bucket = self._failures.get(key)
        if bucket:
            bucket.pop()
            if not bucket:
                del self._failures[key]

    def reset(self) -> None:
        self._failures.clear()
