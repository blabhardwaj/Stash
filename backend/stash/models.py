import uuid
from datetime import datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Computed, ForeignKey, Index, LargeBinary, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NOW = text("now()")
EMBED_DIMS = 768
SEARCH_WORDS = """setweight(to_tsvector('simple', coalesce(title, '')), 'A')
 || setweight(to_tsvector('simple', coalesce(note, '')), 'A')
 || setweight(jsonb_to_tsvector('simple', data, '["string"]'), 'B')
 || setweight(to_tsvector('simple', coalesce(body, '')), 'C')"""


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {datetime: TIMESTAMP(timezone=True), dict[str, Any]: JSONB, str: Text}


def _uuid_key():
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _owner():
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_key()
    name: Mapped[str] = mapped_column(unique=True)
    key_hash: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class LoginSession(Base):
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = _owner()
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("user_id", "url"), Index("items_words", "words", postgresql_using="gin"))

    id: Mapped[uuid.UUID] = _uuid_key()
    user_id: Mapped[uuid.UUID] = _owner()
    url: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="processing")
    kind: Mapped[str] = mapped_column(server_default="link")
    title: Mapped[str | None]
    note: Mapped[str | None]
    image_url: Mapped[str | None]
    data: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    body: Mapped[str | None] = mapped_column(deferred=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIMS), deferred=True)
    words: Mapped[str] = mapped_column(TSVECTOR, Computed(SEARCH_WORDS, persisted=True), deferred=True)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    opened_at: Mapped[datetime | None]


class StoredFile(Base):
    __tablename__ = "files"

    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = _owner()
    media_type: Mapped[str]
    body: Mapped[bytes] = mapped_column(LargeBinary)


class SpotifyAccount(Base):
    __tablename__ = "spotify_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    refresh_token: Mapped[str]
    playlist_id: Mapped[str | None]


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    track_id: Mapped[str] = mapped_column(primary_key=True)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("jobs_due", "run_after", postgresql_where=text("status = 'queued'")),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[uuid.UUID] = _owner()
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("items.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    error: Mapped[str | None]
    run_after: Mapped[datetime] = mapped_column(server_default=NOW)
    started_at: Mapped[datetime | None]


SCOPED = (Item, Job, StoredFile, SpotifyAccount, PlaylistTrack)
