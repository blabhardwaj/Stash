import logging

import httpx

from stash import ai, media, netguard, readers, spotify
from stash.card import Card, Upload

log = logging.getLogger("stash.pipeline")

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; Stash)"}
TAKES_NOTES = ("article", "video", "reel", "pdf", "screenshot")


def web() -> httpx.AsyncClient:
    return netguard.client(follow_redirects=True, timeout=20, headers=HEADERS)


async def build(url: str, upload: Upload | None) -> Card:
    async with web() as http:
        card = await _read(http, url, upload)
        if card.audio and (spoken := await ai.transcribe(card.audio)):
            card.text = f"{card.text or ''}\n\n{spoken}".strip()
        if card.kind in TAKES_NOTES:
            await _add_notes(http, card, upload if card.kind == "screenshot" else None)
    card.embedding = await ai.embed(_words(card), "RETRIEVAL_DOCUMENT")
    return card


async def _read(http: httpx.AsyncClient, url: str, upload: Upload | None) -> Card:
    if upload is None:
        return await readers.read(http, url)
    if upload.media_type == "application/pdf":
        try:
            return await media.read_pdf(upload.body, upload.name)
        except readers.CannotRead as e:
            return Card("pdf", upload.name, data={"reason": str(e)})
    return Card("screenshot", upload.name.rsplit(".", 1)[0] or "Screenshot")


async def _add_notes(http: httpx.AsyncClient, card: Card, image: Upload | None) -> None:
    notes = await ai.take_notes(card.text or "", image)
    if notes is None:
        return
    card.data.update(summary=notes.summary, points=notes.points)
    if card.kind in ("reel", "screenshot"):
        card.title = notes.title
    try:
        card.data["songs"] = await spotify.match(http, notes.songs)
    except httpx.HTTPError as e:
        log.warning("song search failed: %s", e)


def _words(card: Card) -> str:
    parts = [card.title, card.data.get("summary"), *card.data.get("points", []), *card.data.get("ingredients", []), card.text]
    return "\n".join(p for p in parts if p)
