from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria
from sqlalchemy.sql.util import find_tables

from stash import scope
from stash.models import SCOPED

_SCOPED_MAPPERS = {m.__mapper__ for m in SCOPED}
_SCOPED_TABLES = {m.__table__ for m in SCOPED}


class WrongUser(RuntimeError):
    pass


class ScopedSession(Session):
    pass


def _touches(state: ORMExecuteState) -> bool:
    if any(m in _SCOPED_MAPPERS for m in state.all_mappers):
        return True
    return any(t in _SCOPED_TABLES for t in find_tables(state.statement, include_crud=True))


@event.listens_for(ScopedSession, "do_orm_execute")
def _scope_queries(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete) or not _touches(state):
        return
    if scope.is_global():
        return
    uid = scope.user_id()
    state.statement = state.statement.options(
        *(with_loader_criteria(m, lambda cls: cls.user_id == uid, include_aliases=True) for m in SCOPED)
    )


@event.listens_for(ScopedSession, "before_flush")
def _check_writes(session: Session, _ctx, _instances) -> None:
    for obj in session.new:
        if isinstance(obj, SCOPED) and getattr(obj, "user_id", None) is None:
            obj.user_id = scope.user_id()
    uid = scope.current()
    if uid is None:
        return
    for obj in (*session.dirty, *session.deleted):
        if isinstance(obj, SCOPED) and obj.user_id != uid:
            raise WrongUser(f"{type(obj).__name__} of another user changed while acting for {uid}")
