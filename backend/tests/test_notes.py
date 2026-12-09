import httpx
import pytest

from stash import ai, media, pipeline, spotify
from stash.ai import Notes, Song
from stash.card import Card, Upload, media_type
from stash.config import get_settings

NOTES = Notes(title="Sour espresso", summary="Grind finer.", points=["Change one thing"], songs=[])


@pytest.fixture
def keys(monkeypatch):
    s = get_settings()
    for name in ("notes_prompt", "groq_api_key", "groq_model", "gemini_api_key", "gemini_model",
                 "spotify_client_id", "spotify_client_secret"):
        monkeypatch.setattr(s, name, "test")
    return s


def model(name, answer):
    async def ask(prompt, text, image):
        if isinstance(answer, Exception):
            raise answer
        return answer.model_copy(update={"title": name}).model_dump_json()

    ask.__name__ = name
    return ask


@pytest.fixture
def models(monkeypatch, keys):
    def use(groq=NOTES, gemini=NOTES):
        monkeypatch.setattr(ai, "ask_groq", model("groq", groq))
        monkeypatch.setattr(ai, "ask_gemini", model("gemini", gemini))

    return use


async def test_short_text_goes_to_groq_and_long_text_to_gemini(models, keys):
    models()
    assert (await ai.take_notes("short")).title == "groq"
    assert (await ai.take_notes("x" * (keys.groq_max_chars + 1))).title == "gemini"


async def test_gemini_answers_when_groq_fails(models):
    models(groq=RuntimeError("rate limited"))
    assert (await ai.take_notes("short")).title == "gemini"


async def test_the_job_is_retried_when_every_model_fails(models):
    models(groq=RuntimeError("down"), gemini=RuntimeError("down"))
    with pytest.raises(ai.Unavailable):
        await ai.take_notes("short")


async def test_no_prompt_means_no_notes(models, monkeypatch, keys):
    models()
    monkeypatch.setattr(keys, "notes_prompt", "")
    assert await ai.take_notes("short") is None


TRACK = {"track_id": "1", "title": "Déjà Vu (feat. Jay-Z)", "artist": "Beyoncé, JAY-Z"}


@pytest.mark.parametrize("title,artist,same", [
    ("Deja Vu", "Beyonce", True), ("Deja Vu", "Beyoncé & Jay-Z", True), ("Deja Vu", "Olivia Rodrigo", False),
    ("Halo", "Beyoncé", False), ("Deja Vu", None, False), ("", "Beyoncé", False)])
def test_a_song_needs_the_right_title_and_artist(title, artist, same):
    assert spotify.is_match(Song(title=title, artist=artist), TRACK) is same


def test_hindi_titles_keep_their_vowels():
    assert spotify.plain("कहाँ") != spotify.plain("कह")


async def test_songs_are_matched_once(keys):
    item = {"id": "7", "name": "Yellow", "artists": [{"name": "Coldplay"}], "album": {"images": [{"url": "https://i/y"}]}}

    def handler(r):
        if r.url.path == "/api/token":
            return httpx.Response(200, json={"access_token": "t"})
        return httpx.Response(200, json={"tracks": {"items": [{**item, "id": "0", "name": "Yellow Submarine"}, item]}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        found = await spotify.match(http, [Song(title="Yellow", artist="Coldplay")] * 2)
    assert [(t["track_id"], t["image_url"]) for t in found] == [("7", "https://i/y")]


async def test_a_reel_gets_notes_from_its_caption_and_speech(monkeypatch, models):
    models()
    seen = []

    async def read(http, url):
        return Card("reel", "caption", text="caption", audio=Upload("reel.m4a", "audio/mp4", b"x"))

    async def transcribe(audio):
        return "grind finer"

    async def embed(text, task):
        seen.append(text)
        return [0.0] * 768

    monkeypatch.setattr(pipeline.readers, "read", read)
    monkeypatch.setattr(ai, "transcribe", transcribe)
    monkeypatch.setattr(ai, "embed", embed)
    card = await pipeline.build("https://www.instagram.com/reel/abc/", None)
    assert card.text == "caption\n\ngrind finer"
    assert card.data["points"] == ["Change one thing"]
    assert "grind finer" in seen[0]


@pytest.mark.parametrize("url,video", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://youtu.be/dQw4w9WgXcQ?t=3", "dQw4w9WgXcQ"),
    ("https://www.youtube.com/watch?list=x&v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ("https://youtube.com.evil.example/watch?v=dQw4w9WgXcQ", None)])
def test_youtube_links(url, video):
    found = media.YOUTUBE_URL.match(url)
    assert (found and found[1]) == video


@pytest.mark.parametrize("body,kind", [(b"%PDF-1.7", "application/pdf"), (b"RIFF\0\0\0\0WEBPVP8 ", "image/webp"),
                                       (b"<svg onload=alert(1)>", None), (b"", None)])
def test_files_are_judged_by_their_content(body, kind):
    assert media_type(body) == kind
