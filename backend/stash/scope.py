import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

ALL = "all"

_current: ContextVar[uuid.UUID | str | None] = ContextVar("stash_user", default=None)


class NoUser(RuntimeError):
    pass


def user_id() -> uuid.UUID:
    who = _current.get()
    if not isinstance(who, uuid.UUID):
        raise NoUser("no current user: wrap this in scope.as_user(...)" if who is None
                     else "this code runs across all users; pass a user explicitly")
    return who


def current() -> uuid.UUID | None:
    who = _current.get()
    return who if isinstance(who, uuid.UUID) else None


def is_global() -> bool:
    return _current.get() == ALL


def set_user(uid: uuid.UUID) -> None:
    _current.set(uid if isinstance(uid, uuid.UUID) else uuid.UUID(str(uid)))


@contextmanager
def as_user(uid: uuid.UUID) -> Iterator[uuid.UUID]:
    token = _current.set(uid if isinstance(uid, uuid.UUID) else uuid.UUID(str(uid)))
    try:
        yield _current.get()
    finally:
        _current.reset(token)


@contextmanager
def every_user() -> Iterator[None]:
    token = _current.set(ALL)
    try:
        yield
    finally:
        _current.reset(token)
