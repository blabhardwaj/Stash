import json
import math
import re
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

import httpx
import lxml.html

from stash import media, netguard, spotify
from stash.card import CannotRead, Card
from stash.config import get_settings

MAX_PAGE_BYTES = 3_000_000
MAX_PDF_BYTES = 10_000_000
MAX_TEXT = 200_000
WORDS_PER_MINUTE = 230
MIN_ARTICLE_WORDS = 80
TEXT = "//body//text()[not(ancestor::script or ancestor::style or ancestor::nav or ancestor::header or ancestor::footer)]"
REPO_URL = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?(?:[?#].*)?$")


async def read(http: httpx.AsyncClient, url: str) -> Card:
    try:
        if repo := REPO_URL.match(url):
            return await read_repo(http, *repo.groups())
        for pattern, reader in ((media.YOUTUBE_URL, media.read_youtube), (media.REEL_URL, media.read_reel),
                                (spotify.TRACK_URL, spotify.read_track)):
            if found := pattern.match(url):
                return await reader(http, found[1])
        body = await fetch(http, url)
        if body.startswith(b"%PDF-"):
            parts = urlsplit(url)
            return await media.read_pdf(body, unquote(parts.path.rsplit("/", 1)[-1]), parts.netloc)
        return read_page(body, url)
    except (CannotRead, netguard.Blocked) as e:
        return link_card(url, str(e))


def _raise_for(r: httpx.Response) -> None:
    if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
        raise CannotRead(f"The site answered {r.status_code}")
    r.raise_for_status()


async def fetch(http: httpx.AsyncClient, url: str) -> bytes:
    async with http.stream("GET", url) as r:
        _raise_for(r)
        kind = r.headers.get("content-type", "html")
        if "html" not in kind and "pdf" not in kind:
            raise CannotRead("Not a web page or a PDF")
        body = bytearray()
        async for chunk in r.aiter_bytes():
            body += chunk
            if "pdf" in kind and len(body) > MAX_PDF_BYTES:
                raise CannotRead("This PDF is over 10 MB")
            if "pdf" not in kind and len(body) > MAX_PAGE_BYTES:
                break
        return bytes(body)


def link_card(url: str, reason: str) -> Card:
    parts = urlsplit(url)
    slug = re.sub(r"[-_]+", " ", parts.path.rstrip("/").rsplit("/", 1)[-1].split(".")[0]).strip()
    return Card("link", slug.capitalize() if " " in slug else parts.netloc, data={"site": parts.netloc, "reason": reason})


async def read_repo(http: httpx.AsyncClient, owner: str, name: str) -> Card:
    headers = {"Accept": "application/vnd.github+json"}
    if token := get_settings().github_token:
        headers["Authorization"] = f"Bearer {token}"
    r = await http.get(f"https://api.github.com/repos/{owner}/{name}", headers=headers)
    _raise_for(r)
    repo = r.json()
    return Card("repo", repo["full_name"], (repo.get("owner") or {}).get("avatar_url"), {
        "site": "github.com",
        "summary": repo.get("description"),
        "language": repo.get("language"),
        "stars": repo.get("stargazers_count"),
        "license": (repo.get("license") or {}).get("spdx_id"),
        "topics": repo.get("topics") or [],
    })


def read_page(body: bytes, url: str) -> Card:
    try:
        page = lxml.html.fromstring(body)
    except (lxml.etree.ParserError, ValueError) as e:
        raise CannotRead("The page is empty") from e

    def meta(*names: str) -> str | None:
        for name in names:
            for value in page.xpath("//meta[@property=$n or @name=$n]/@content", n=name):
                if value.strip():
                    return clean(value)
        return None

    title = meta("og:title") or clean(page.findtext(".//title") or "")
    image = web_url(meta("og:image"), url)
    data = {"site": meta("og:site_name") or urlsplit(url).netloc, "author": meta("author"),
            "summary": meta("og:description", "description")}
    if recipe := find_recipe(page):
        return recipe_card(recipe, title, image, data, url)
    text = " ".join(" ".join(page.xpath(TEXT)).split())
    words = len(text.split())
    if not title:
        raise CannotRead("The page has no title")
    if words < MIN_ARTICLE_WORDS:
        return Card("link", title, image, data)
    return Card("article", title, image, {**data, "read_minutes": math.ceil(words / WORDS_PER_MINUTE)}, text=text[:MAX_TEXT])


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(value))).strip()


def web_url(value: Any, base: str) -> str | None:
    while isinstance(value, (list, dict)):
        value = value.get("url") if isinstance(value, dict) else next(iter(value), None)
    if not isinstance(value, str) or not value:
        return None
    full = urljoin(base, value)
    return full if urlsplit(full).scheme in ("http", "https") else None


def _nodes(node: Any):
    if isinstance(node, list):
        for n in node:
            yield from _nodes(n)
    elif isinstance(node, dict):
        yield node
        yield from _nodes(node.get("@graph", []))


def find_recipe(page) -> dict[str, Any] | None:
    for raw in page.xpath('//script[@type="application/ld+json"]/text()'):
        try:
            nodes = list(_nodes(json.loads(raw)))
        except ValueError:
            continue
        for node in nodes:
            types = node.get("@type")
            if "Recipe" in (types if isinstance(types, list) else [types]) and node.get("recipeIngredient"):
                return node
    return None


def recipe_card(node: dict[str, Any], title: str, image: str | None, data: dict[str, Any], url: str) -> Card:
    ingredients = node["recipeIngredient"]
    return Card("recipe", clean(node.get("name") or title or "Recipe"), web_url(node.get("image"), url) or image, {
        **data,
        "servings": first_number(node.get("recipeYield")),
        "minutes": iso_minutes(node.get("totalTime")),
        "ingredients": [clean(i) for i in (ingredients if isinstance(ingredients, list) else [ingredients])],
        "steps": list(recipe_steps(node.get("recipeInstructions"))),
    })


def recipe_steps(node: Any):
    if isinstance(node, str) and clean(node):
        yield clean(node)
    elif isinstance(node, list):
        for n in node:
            yield from recipe_steps(n)
    elif isinstance(node, dict):
        yield from recipe_steps(node.get("itemListElement") or node.get("text"))


def first_number(value: Any) -> int | None:
    m = re.search(r"\d+", str(value or ""))
    return int(m.group()) if m else None


def iso_minutes(value: Any) -> int | None:
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?)?", str(value or ""))
    if not m:
        return None
    days, hours, minutes = (int(g or 0) for g in m.groups())
    return days * 1440 + hours * 60 + minutes or None
