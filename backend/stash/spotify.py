import base64
import hashlib
import logging
import re
import unicodedata
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from stash import scope
from stash.ai import Song
from stash.card import CannotRead, Card
from stash.config import get_settings
from stash.models import PlaylistTrack, SpotifyAccount

log = logging.getLogger("stash.spotify")

API = "https://api.spotify.com/v1"
ACCOUNTS = "https://accounts.spotify.com"
LYRICS = "https://lrclib.net/api/get"
SCOPES = "playlist-modify-private"
PLAYLIST = "Stash"
TRACK_URL = re.compile(r"^https?://open\.spotify\.com/(?:intl-\w+/)?track/(\w+)")


def available() -> bool:
    s = get_settings()
    return bool(s.spotify_client_id and s.spotify_client_secret)


def can_connect() -> bool:
    s = get_settings()
    return available() and bool(s.spotify_redirect_uri and s.secret_key)


def _box() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(get_settings().secret_key.encode()).digest()))


def connect_url(state: str) -> str:
    s = get_settings()
    return f"{ACCOUNTS}/authorize?" + urlencode({
        "client_id": s.spotify_client_id, "response_type": "code", "redirect_uri": s.spotify_redirect_uri,
        "scope": SCOPES, "state": state})


async def _token(http: httpx.AsyncClient, **form: str) -> dict[str, Any]:
    s = get_settings()
    r = await http.post(f"{ACCOUNTS}/api/token", data=form, auth=(s.spotify_client_id, s.spotify_client_secret))
    r.raise_for_status()
    return r.json()


async def _app_token(http: httpx.AsyncClient) -> str:
    return (await _token(http, grant_type="client_credentials"))["access_token"]


async def _call(http: httpx.AsyncClient, token: str, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    r = await http.request(method, f"{API}{path}", headers={"Authorization": f"Bearer {token}"}, **kwargs)
    r.raise_for_status()
    return r.json()


async def account(s: AsyncSession) -> SpotifyAccount | None:
    return (await s.scalars(select(SpotifyAccount))).one_or_none()


async def connect(http: httpx.AsyncClient, s: AsyncSession, code: str) -> None:
    tokens = await _token(http, grant_type="authorization_code", code=code,
                          redirect_uri=get_settings().spotify_redirect_uri)
    sealed = _box().encrypt(tokens["refresh_token"].encode()).decode()
    row = insert(SpotifyAccount).values(user_id=scope.user_id(), refresh_token=sealed)
    await s.execute(row.on_conflict_do_update(index_elements=["user_id"], set_={"refresh_token": sealed}))
    await s.commit()


def _track(t: dict[str, Any]) -> dict[str, Any]:
    images = (t.get("album") or {}).get("images") or []
    return {"track_id": t["id"], "title": t["name"], "artist": ", ".join(a["name"] for a in t["artists"]),
            "spotify_url": f"https://open.spotify.com/track/{t['id']}",
            "image_url": images[0]["url"] if images else None}


def plain(text: str) -> str:
    text = re.sub(r"\(.*?\)|\[.*?\]|\s-\s.*$|\b(?:feat|ft)\b.*$", "", text.casefold())
    letters = (c for c in unicodedata.normalize("NFKD", text) if not "\u0300" <= c <= "\u036f")
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in letters).split())


def is_match(song: Song, track: dict[str, Any]) -> bool:
    if not song.artist or not plain(song.title) or plain(song.title) != plain(track["title"]):
        return False
    artists = {plain(a) for a in track["artist"].split(",")}
    return any(plain(a) in artists for a in re.split(r",|&| and | x ", song.artist) if plain(a))


async def match(http: httpx.AsyncClient, songs: list[Song]) -> list[dict[str, Any]]:
    wanted = [s for s in songs if s.artist]
    if not wanted or not available():
        return []
    token = await _app_token(http)
    found: dict[str, dict[str, Any]] = {}
    for song in wanted:
        r = await _call(http, token, "GET", "/search",
                        params={"q": f"{song.title} {song.artist}", "type": "track", "limit": 5})
        track = next((t for t in map(_track, r["tracks"]["items"]) if is_match(song, t)), None)
        if track:
            found[track["track_id"]] = track
    return list(found.values())


async def read_track(http: httpx.AsyncClient, track_id: str) -> Card:
    if not available():
        raise CannotRead("Add Spotify keys to read songs")
    track = _track(await _call(http, await _app_token(http), "GET", f"/tracks/{track_id}"))
    return Card("song", track["title"], track["image_url"],
                {"site": "Spotify", "author": track["artist"], "songs": [track]}, text=await lyrics(http, track))


async def lyrics(http: httpx.AsyncClient, track: dict[str, Any]) -> str | None:
    try:
        r = await http.get(LYRICS, params={"track_name": track["title"], "artist_name": track["artist"].split(",")[0]})
        return (r.json().get("plainLyrics") or None) if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError) as e:
        log.info("no lyrics for %s: %s", track["title"], e)
        return None


async def add_to_playlist(http: httpx.AsyncClient, s: AsyncSession, songs: list[dict[str, Any]]) -> None:
    mine = await account(s)
    if mine is None or not songs:
        return
    tokens = await _token(http, grant_type="refresh_token", refresh_token=_box().decrypt(mine.refresh_token).decode())
    if renewed := tokens.get("refresh_token"):
        mine.refresh_token = _box().encrypt(renewed.encode()).decode()
        await s.commit()
    token = tokens["access_token"]
    if mine.playlist_id is None:
        mine.playlist_id = (await _call(http, token, "POST", "/me/playlists",
                                        json={"name": PLAYLIST, "public": False}))["id"]
        await s.commit()
    playlist = mine.playlist_id
    for song in songs:
        new = insert(PlaylistTrack).values(user_id=scope.user_id(), track_id=song["track_id"])
        if await s.scalar(new.on_conflict_do_nothing().returning(PlaylistTrack.track_id)):
            await _call(http, token, "POST", f"/playlists/{playlist}/items",
                        json={"uris": [f"spotify:track:{song['track_id']}"]})
            await s.commit()
