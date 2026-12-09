import asyncio
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from stash import ai
from stash.models import Item

LIMIT = 20
RANK_OFFSET = 60
EMBED_WAIT_SECONDS = 3


async def by_words(s: AsyncSession, query: str) -> list[uuid.UUID]:
    q = func.websearch_to_tsquery("simple", query)
    found = select(Item.id).where(Item.words.op("@@")(q)).order_by(func.ts_rank(Item.words, q).desc()).limit(LIMIT)
    return list(await s.scalars(found))


async def by_meaning(s: AsyncSession, query: str) -> list[uuid.UUID]:
    try:
        vector = await asyncio.wait_for(ai.embed(query, "RETRIEVAL_QUERY"), EMBED_WAIT_SECONDS)
    except TimeoutError:
        return []
    if vector is None:
        return []
    near = select(Item.id).where(Item.embedding.is_not(None)).order_by(Item.embedding.cosine_distance(vector))
    return list(await s.scalars(near.limit(LIMIT)))


def merge(*rankings: list[uuid.UUID]) -> list[uuid.UUID]:
    scores: dict[uuid.UUID, float] = {}
    for ranking in rankings:
        for place, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0) + 1 / (RANK_OFFSET + place)
    return sorted(scores, key=scores.__getitem__, reverse=True)[:LIMIT]


async def search(s: AsyncSession, query: str) -> list[uuid.UUID]:
    return merge(await by_words(s, query), await by_meaning(s, query))
