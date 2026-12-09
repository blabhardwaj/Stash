import httpcore
import httpx
import pytest

from stash import netguard


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    table = {"public.example": ["93.184.216.34"], "inside.example": ["10.0.0.5"],
             "mixed.example": ["93.184.216.34", "127.0.0.1"], "localhost": ["127.0.0.1", "::1"]}

    async def resolve(host):
        return table[host]

    monkeypatch.setattr(netguard, "resolve", resolve)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://169.254.169.254/computeMetadata/v1/", "http://[::1]/", "http://10.1.2.3/",
    "http://192.168.0.1/", "http://[::ffff:127.0.0.1]/", "http://inside.example/", "http://mixed.example/",
    "file:///etc/passwd", "http://localhost:8000/",
])
async def test_blocks_private_targets(url):
    with pytest.raises(netguard.Blocked):
        await netguard.check(url)


async def test_allows_public_target():
    await netguard.check("https://public.example/page")


async def test_blocks_redirect_into_private_network():
    def handler(request):
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        return httpx.Response(200, text="secret")

    async with netguard.client(transport=httpx.MockTransport(handler), follow_redirects=True) as c:
        with pytest.raises(netguard.Blocked):
            await c.get("https://public.example/")


class Recorder(httpcore.AsyncNetworkBackend):
    def __init__(self):
        self.hosts = []
        self.mock = httpcore.AsyncMockBackend([b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n", b"ok"])

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.hosts.append(host)
        return await self.mock.connect_tcp(host, port)


async def test_connects_to_the_address_it_checked():
    rec = Recorder()
    async with netguard.client(transport=netguard.pinned_transport(rec)) as c:
        r = await c.get("http://public.example/page")
    assert r.text == "ok"
    assert rec.hosts == ["93.184.216.34"]
    assert r.request.headers["host"] == "public.example"


async def test_second_dns_answer_cannot_point_inside(monkeypatch):
    answers = iter([["93.184.216.34"], ["169.254.169.254"]])

    async def rebinding(host):
        return next(answers)

    monkeypatch.setattr(netguard, "resolve", rebinding)
    rec = Recorder()
    async with netguard.client(transport=netguard.pinned_transport(rec)) as c:
        with pytest.raises(netguard.Blocked):
            await c.get("http://rebind.example/")
    assert rec.hosts == []


async def test_default_client_is_pinned():
    async with netguard.client() as c:
        assert isinstance(c._transport._pool._network_backend, netguard.PinnedBackend)
