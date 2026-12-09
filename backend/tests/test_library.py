import httpx
import pytest
from sqlalchemy import select

from stash import ai, scope, search, spotify
from stash.config import get_settings
from stash.db import Session
from stash.media import read_pdf
from stash.models import Item, PlaylistTrack, SpotifyAccount
from stash.worker import run_once
from tests.conftest import new_user
from tests.test_api import signed_in

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def pdf(text):
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    return b"%PDF-1.4\n" + b"".join(b"%d 0 obj%s endobj\n" % (i, o) for i, o in enumerate(objects, 1)) + \
        b"trailer<</Root 1 0 R/Size 6>>\n%%EOF"


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for name in ("groq_api_key", "gemini_api_key"):
        monkeypatch.setattr(get_settings(), name, "")


async def test_pdf_text_is_read():
    card = await read_pdf(pdf("Lease notice period"), "lease.pdf")
    assert (card.kind, card.title, card.data["pages"]) == ("pdf", "lease", 1)
    assert "Lease notice period" in card.text


async def test_an_uploaded_pdf_can_be_found_by_its_text(browser):
    client = await signed_in(browser, "a")
    saved = (await client.post("/api/uploads?name=lease.pdf", content=pdf("Lease notice period"))).json()
    assert await run_once()
    assert (await client.get("/api/search?q=notice")).json() == [saved["id"]]
    assert "notice" in (await client.get(f"/api/saves/{saved['id']}")).json()["body"]
    assert "body" not in (await client.get("/api/saves")).json()[0]


async def test_a_screenshot_is_private_to_its_owner(browser):
    a, b = await signed_in(browser, "a"), await signed_in(browser, "b")
    saved = (await a.post("/api/uploads?name=shot.png", content=PNG)).json()
    assert await run_once()
    [item] = (await a.get("/api/saves")).json()
    assert item["kind"] == "screenshot"
    image = await a.get(item["image_url"])
    assert (image.content, image.headers["content-type"]) == (PNG, "image/png")
    assert (await b.get(item["image_url"])).status_code == 404
    assert (await b.get(f"/api/saves/{saved['id']}")).status_code == 404
    assert (await b.get("/api/search?q=shot")).json() == []


async def test_uploads_are_checked(browser, monkeypatch):
    client = await signed_in(browser, "a")
    assert (await client.post("/api/uploads?name=x.svg", content=b"<svg/>")).status_code == 415
    assert (await client.post("/api/uploads?name=x.png", content=PNG + b"0" * 10_000_000)).status_code == 413
    assert (await browser().post("/api/uploads?name=x.png", content=PNG)).status_code == 401


async def test_search_finds_words_and_meaning(owner, monkeypatch):
    def vector(*start):
        return [*start, *[0.0] * (768 - len(start))]

    async def embed(text, task):
        return vector(0.0, 1.0)

    monkeypatch.setattr(ai, "embed", embed)
    async with Session() as s, s.begin():
        rice = Item(url="https://e.com/1", title="Rice bowl", embedding=vector(1.0))
        curry = Item(url="https://e.com/2", title="Curry", embedding=vector(0.1, 1.0))
        both = Item(url="https://e.com/3", title="Dinner", data={"points": ["rice first"]}, embedding=vector(0.5, 1.0))
        s.add_all([rice, curry, both])
    async with Session() as s:
        assert set(await search.by_words(s, "rice")) == {rice.id, both.id}
        assert await search.by_meaning(s, "rice") == [curry.id, both.id, rice.id]
        assert (await search.search(s, "rice"))[-1] == curry.id
    other, _ = await new_user("other")
    with scope.as_user(other):
        async with Session() as s:
            assert await search.search(s, "rice") == []


async def test_a_song_is_added_to_the_playlist_once(owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "test")
    calls = []

    def handler(r):
        calls.append(r.url.path)
        return httpx.Response(200, json={"access_token": "t", "refresh_token": "new", "id": "list"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http, Session() as s:
        await spotify.add_to_playlist(http, s, [{"track_id": "7"}])
        assert calls == []
        await spotify.connect(http, s, "code")
        await spotify.add_to_playlist(http, s, [{"track_id": "7"}])
        await spotify.add_to_playlist(http, s, [{"track_id": "7"}])
        assert (await s.scalars(select(PlaylistTrack.track_id))).all() == ["7"]
        assert "new" not in (await s.scalars(select(SpotifyAccount.refresh_token))).one()
    assert calls.count("/v1/me/playlists") == 1
    assert calls.count("/v1/playlists/list/items") == 1


async def test_spotify_connect_checks_the_state(browser, monkeypatch):
    s = get_settings()
    for name in ("spotify_client_id", "spotify_client_secret", "spotify_redirect_uri", "secret_key"):
        monkeypatch.setattr(s, name, "test")
    client = await signed_in(browser, "a")
    assert (await client.get("/api/spotify")).json() == {"available": True, "connected": False, "playlist_url": None}
    assert (await client.get("/api/spotify/connect")).headers["location"].startswith("https://accounts.spotify.com/")
    assert (await client.get("/api/spotify/callback?state=forged&code=x")).status_code == 400
