import pytest

from stash.card import Card
from stash.worker import run_once
from tests.conftest import new_user

URL = "https://example.com/post"


async def signed_in(browser, name):
    _, key = await new_user(name)
    client = browser()
    assert (await client.post("/api/login", json={"key": key})).status_code == 200
    return client


@pytest.mark.parametrize("method,path", [("GET", "/api/saves"), ("POST", "/api/saves"),
                                         ("DELETE", "/api/saves/00000000-0000-0000-0000-000000000000")])
async def test_saves_need_a_sign_in(browser, method, path):
    assert (await browser().request(method, path, json={"url": URL})).status_code == 401


async def test_a_wrong_key_is_refused(browser):
    r = await browser().post("/api/login", json={"key": "nope"})
    assert r.status_code == 401
    assert "set-cookie" not in r.headers


async def test_save_read_and_delete(browser):
    client = await signed_in(browser, "a")
    saved = (await client.post("/api/saves", json={"url": URL})).json()
    assert saved["status"] == "processing"
    assert (await client.post("/api/saves", json={"url": URL})).json()["id"] == saved["id"]

    async def reader(url, upload):
        return Card("article", "Post")

    assert await run_once(reader)
    assert not await run_once(reader)
    assert [s["title"] for s in (await client.get("/api/saves")).json()] == ["Post"]
    assert (await client.delete(f"/api/saves/{saved['id']}")).json() == {"deleted": saved["id"]}
    assert (await client.get("/api/saves")).json() == []


async def test_users_cannot_see_or_delete_each_others_saves(browser):
    a, b = await signed_in(browser, "a"), await signed_in(browser, "b")
    saved = (await a.post("/api/saves", json={"url": URL})).json()
    assert (await b.get("/api/saves")).json() == []
    assert (await b.delete(f"/api/saves/{saved['id']}")).status_code == 404
    assert (await b.post("/api/saves", json={"url": URL})).json()["id"] != saved["id"]


async def test_sign_out_ends_the_session(browser):
    client = await signed_in(browser, "a")
    cookie = client.cookies["stash_session"]
    await client.post("/api/logout")
    client.cookies.set("stash_session", cookie)
    assert (await client.get("/api/saves")).status_code == 401


async def test_only_web_links_are_accepted(browser):
    client = await signed_in(browser, "a")
    assert (await client.post("/api/saves", json={"url": "javascript:alert(1)"})).status_code == 422


async def test_title_note_and_opened_can_be_changed(browser):
    client = await signed_in(browser, "a")
    path = f"/api/saves/{(await client.post('/api/saves', json={'url': URL})).json()['id']}"
    saved = (await client.patch(path, json={"title": " Better title ", "note": "Try it on Sunday"})).json()
    assert (saved["title"], saved["note"], saved["opened_at"]) == ("Better title", "Try it on Sunday", None)
    first = (await client.patch(path, json={"opened": True})).json()
    assert first["opened_at"] and first["note"] == "Try it on Sunday"
    assert (await client.patch(path, json={"opened": True})).json()["opened_at"] == first["opened_at"]
    assert (await client.patch(path, json={"note": " "})).json()["note"] is None
    assert (await client.patch(path, json={"title": "x" * 201})).status_code == 422


async def test_users_cannot_change_each_others_saves(browser):
    a, b = await signed_in(browser, "a"), await signed_in(browser, "b")
    saved = (await a.post("/api/saves", json={"url": URL})).json()
    assert (await b.patch(f"/api/saves/{saved['id']}", json={"title": "Mine"})).status_code == 404
    assert (await a.get("/api/saves")).json()[0]["title"] is None


async def test_notes_are_searchable(browser):
    client = await signed_in(browser, "a")
    saved = (await client.post("/api/saves", json={"url": URL})).json()
    await client.patch(f"/api/saves/{saved['id']}", json={"note": "for the housewarming"})
    assert (await client.get("/api/search", params={"q": "housewarming"})).json() == [saved["id"]]


async def test_me_is_the_signed_in_user(browser):
    client = await signed_in(browser, "a")
    assert (await client.get("/api/me")).json()["name"] == "a"
    assert (await browser().get("/api/me")).status_code == 401
