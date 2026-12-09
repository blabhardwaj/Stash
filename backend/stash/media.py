import asyncio
import re
import tempfile
from pathlib import Path

import httpx

from stash import netguard
from stash.card import CannotRead, Card, Upload, media_type

YOUTUBE_URL = re.compile(
    r"^https?://(?:(?:www\.|m\.)?youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/)|youtu\.be/)([\w-]{11})")
REEL_URL = re.compile(r"^https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reel|reels|tv)/([\w-]+)")
MAX_VIDEO_BYTES = 24_000_000
MAX_THUMBNAIL_BYTES = 2_000_000
MAX_PDF_PAGES = 100
MAX_TEXT = 200_000
CAPTION_LANGUAGES = ["en", "hi"]


def captions(video_id: str) -> str | None:
    from youtube_transcript_api import NoTranscriptFound, TranscriptsDisabled, VideoUnavailable, YouTubeTranscriptApi

    try:
        listing = YouTubeTranscriptApi().list(video_id)
        try:
            transcript = listing.find_transcript(CAPTION_LANGUAGES)
        except NoTranscriptFound:
            transcript = next(iter(listing))
        return " ".join(s.text for s in transcript.fetch())
    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable, StopIteration):
        return None


async def read_youtube(http: httpx.AsyncClient, video_id: str) -> Card:
    r = await http.get("https://www.youtube.com/oembed",
                       params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"})
    if r.status_code in (400, 401, 403, 404):
        raise CannotRead("YouTube says this video is private or gone")
    r.raise_for_status()
    video = r.json()
    text = await asyncio.to_thread(captions, video_id)
    data = {"site": "YouTube", "author": video.get("author_name")}
    if not text:
        data["reason"] = "This video has no captions"
    return Card("video", video["title"], video.get("thumbnail_url"), data, text=text)


def download_reel(code: str) -> tuple[dict, Upload | None]:
    from yt_dlp import DownloadError, YoutubeDL

    with tempfile.TemporaryDirectory() as folder:
        options = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "socket_timeout": 30,
                   "format": "bestaudio[ext=m4a]/best[ext=mp4]/best", "max_filesize": MAX_VIDEO_BYTES,
                   "outtmpl": f"{folder}/reel.%(ext)s", "cachedir": False}
        try:
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(f"https://www.instagram.com/reel/{code}/", download=True)
        except DownloadError as e:
            raise CannotRead("Instagram didn't give the video. It may be private") from e
        files = list(Path(folder).glob("reel.*"))
        return info, Upload(files[0].name, "audio/mp4", files[0].read_bytes()) if files else None


async def read_reel(http: httpx.AsyncClient, code: str) -> Card:
    info, audio = await asyncio.to_thread(download_reel, code)
    caption = (info.get("description") or "").strip()
    title = caption.splitlines()[0][:80] if caption else info.get("title") or "Reel"
    return Card("reel", title, data={"site": "Instagram", "author": info.get("uploader")}, text=caption, audio=audio,
                thumbnail=await thumbnail(http, info.get("thumbnail")))


async def thumbnail(http: httpx.AsyncClient, url: str | None) -> Upload | None:
    if not url:
        return None
    body = bytearray()
    try:
        async with http.stream("GET", url) as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_THUMBNAIL_BYTES:
                    return None
    except (httpx.HTTPError, netguard.Blocked):
        return None
    kind = media_type(bytes(body[:16]))
    return Upload("thumbnail", kind, bytes(body)) if kind and kind.startswith("image/") else None


def pdf_text(body: bytes) -> tuple[str, str, int]:
    import pypdfium2

    try:
        pdf = pypdfium2.PdfDocument(body)
    except pypdfium2.PdfiumError as e:
        raise CannotRead("This PDF is locked or damaged") from e
    try:
        pages = [pdf[i].get_textpage().get_text_range() for i in range(min(len(pdf), MAX_PDF_PAGES))]
        return pdf.get_metadata_value("Title"), "\n".join(pages).replace("\r", "").replace("\0", ""), len(pdf)
    finally:
        pdf.close()


async def read_pdf(body: bytes, name: str, site: str | None = None) -> Card:
    title, text, pages = await asyncio.to_thread(pdf_text, body)
    data = {"site": site, "pages": pages}
    if not text.strip():
        data["reason"] = "There's no text in this PDF. It may be a scan"
    return Card("pdf", title.strip() or re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE) or "Document", data=data, text=text[:MAX_TEXT])
