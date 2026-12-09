import asyncio
import ipaddress
import socket
from typing import Any

import httpcore
import httpx


class Blocked(httpx.HTTPError):
    def __init__(self, message: str):
        super().__init__(message)


async def resolve(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [i[4][0] for i in infos]


def _public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _require_public(host: str, addrs: list[str]) -> list[str]:
    if not addrs or not all(_public(a) for a in addrs):
        raise Blocked(f"private address for {host}")
    return addrs


async def public_addrs(host: str) -> list[str]:
    bare = host.strip("[]")
    try:
        addrs = [bare] if _is_ip(bare) else await resolve(host)
    except OSError as e:
        raise Blocked(f"cannot resolve {host}") from e
    return _require_public(host, addrs)


def _host(url: httpx.URL | str) -> str:
    u = httpx.URL(str(url))
    if u.scheme not in ("http", "https"):
        raise Blocked(f"scheme not allowed: {u.scheme}")
    if not u.host:
        raise Blocked("no host")
    return u.host


async def check(url: httpx.URL | str) -> None:
    await public_addrs(_host(url))


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.split("%")[0])
        return True
    except ValueError:
        return False


async def _hook(request: httpx.Request) -> None:
    await check(request.url)


class PinnedBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, inner: httpcore.AsyncNetworkBackend | None = None):
        self.inner = inner or httpcore.AnyIOBackend()

    async def connect_tcp(self, host: str, port: int, timeout: float | None = None,
                          local_address: str | None = None, socket_options: Any = None) -> httpcore.AsyncNetworkStream:
        last: Exception | None = None
        for addr in await public_addrs(host):
            try:
                return await self.inner.connect_tcp(addr, port, timeout=timeout, local_address=local_address,
                                                    socket_options=socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as e:
                last = e
        raise last or httpcore.ConnectError(f"cannot connect to {host}")

    async def connect_unix_socket(self, *args: Any, **kwargs: Any) -> httpcore.AsyncNetworkStream:
        raise Blocked("unix sockets not allowed")

    async def sleep(self, seconds: float) -> None:
        await self.inner.sleep(seconds)


def pinned_transport(inner: httpcore.AsyncNetworkBackend | None = None) -> httpx.AsyncHTTPTransport:
    t = httpx.AsyncHTTPTransport()
    t._pool._network_backend = PinnedBackend(inner)
    return t


def client(**kwargs: Any) -> httpx.AsyncClient:
    hooks = kwargs.pop("event_hooks", {})
    hooks = {**hooks, "request": [_hook, *hooks.get("request", [])]}
    kwargs.setdefault("transport", pinned_transport())
    return httpx.AsyncClient(event_hooks=hooks, trust_env=False, **kwargs)
