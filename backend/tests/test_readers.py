import json

import httpx
import pytest

from stash.card import CannotRead
from stash.readers import REPO_URL, fetch, iso_minutes, link_card, read_page, read_repo

RECIPE = {"@graph": [{"@type": "WebPage"}, {
    "@type": ["Recipe"], "name": "Dal <b>fry</b>", "image": [{"url": "/dal.jpg"}], "recipeYield": ["4 servings"],
    "totalTime": "PT1H10M", "recipeIngredient": ["1 cup toor dal", "salt"],
    "recipeInstructions": [{"@type": "HowToSection", "itemListElement": [{"text": "Boil the dal."}]}, "Serve."]}]}


def page(head="", body=""):
    return f"<html><head>{head}</head><body>{body}</body></html>".encode()


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_a_recipe_comes_from_the_page_data():
    card = read_page(page(f'<script type="application/ld+json">{json.dumps(RECIPE)}</script>'), "https://food.example/dal")
    assert (card.kind, card.title, card.image_url) == ("recipe", "Dal fry", "https://food.example/dal.jpg")
    assert card.data["servings"] == 4
    assert card.data["minutes"] == 70
    assert card.data["ingredients"] == ["1 cup toor dal", "salt"]
    assert card.data["steps"] == ["Boil the dal.", "Serve."]


def test_an_article_gets_a_read_time():
    card = read_page(page('<meta property="og:title" content="On saving">', f"<p>{'word ' * 500}</p>"), "https://blog.example/a")
    assert (card.kind, card.title, card.data["read_minutes"]) == ("article", "On saving", 3)


def test_an_article_without_paragraph_tags_still_counts():
    card = read_page(page("<title>Essay</title>", f"<table><td>{'word ' * 500}</td></table>"), "https://blog.example/a")
    assert card.kind == "article"


def test_menus_and_scripts_are_not_read_as_text():
    body = f"<nav>{'menu ' * 500}</nav><script>{'code ' * 500}</script><p>short</p>"
    assert read_page(page("<title>Hi</title>", body), "https://blog.example/a").kind == "link"


def test_a_short_page_stays_a_link():
    assert read_page(page("<title>Hi</title>", "<p>short</p>"), "https://blog.example/a").kind == "link"


def test_an_image_must_be_a_web_address():
    head = '<title>Hi</title><meta property="og:image" content="javascript:alert(1)">'
    assert read_page(page(head), "https://blog.example/a").image_url is None


def test_an_empty_page_cannot_be_read():
    with pytest.raises(CannotRead):
        read_page(b"", "https://blog.example/a")


def test_an_unreadable_link_is_named_after_its_address():
    assert link_card("https://blog.example/how-to-rest.html", "gone").title == "How to rest"


async def test_a_missing_page_is_not_retried_but_a_broken_site_is():
    async with client(lambda r: httpx.Response(404)) as http:
        with pytest.raises(CannotRead):
            await fetch(http, "https://blog.example/a")
    async with client(lambda r: httpx.Response(503)) as http:
        with pytest.raises(httpx.HTTPStatusError):
            await fetch(http, "https://blog.example/a")


async def test_a_repo_card():
    repo = {"full_name": "pallets/flask", "description": "Web framework", "language": "Python", "stargazers_count": 5,
            "license": {"spdx_id": "BSD-3-Clause"}, "owner": {"avatar_url": "https://img.example/p.png"}}
    async with client(lambda r: httpx.Response(200, json=repo)) as http:
        card = await read_repo(http, "pallets", "flask")
    assert (card.kind, card.title, card.data["language"]) == ("repo", "pallets/flask", "Python")


@pytest.mark.parametrize("url,is_repo", [("https://github.com/pallets/flask", True),
                                         ("https://github.com/pallets/flask/issues/1", False)])
def test_only_repo_pages_count_as_repos(url, is_repo):
    assert bool(REPO_URL.match(url)) is is_repo


@pytest.mark.parametrize("value,minutes", [("PT45M", 45), ("P1DT2H", 1560), ("soon", None), (None, None)])
def test_iso_minutes(value, minutes):
    assert iso_minutes(value) == minutes
