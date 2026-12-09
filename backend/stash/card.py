from dataclasses import dataclass, field
from typing import Any


@dataclass
class Upload:
    name: str
    media_type: str
    body: bytes


@dataclass
class Card:
    kind: str
    title: str
    image_url: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    text: str | None = None
    audio: Upload | None = None
    thumbnail: Upload | None = None
    embedding: list[float] | None = None


class CannotRead(Exception):
    pass


MEDIA_TYPES = {b"%PDF-": "application/pdf", b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def media_type(body: bytes) -> str | None:
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for magic, kind in MEDIA_TYPES.items() if body.startswith(magic)), None)
