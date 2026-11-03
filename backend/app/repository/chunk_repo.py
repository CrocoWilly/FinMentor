"""The retrieval read path — one query, kept in its own module because it is the only
performance-sensitive SQL in the epic and should be easy to find."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import Document
from app.db.models.document_chunk import DocumentChunk


async def search_similar(
    session: AsyncSession,
    *,
    query_vector: list[float],
    top_k: int,
    threshold: float,
) -> list[tuple[DocumentChunk, str, str, float]]:
    """Nearest chunks above `threshold`, most similar first.

    Sequential scan by design: a few hundred chunks scan in milliseconds, and HNSW is an
    approximate index that trades recall for speed this corpus does not need (ADR-0012).
    """
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    similarity = (1 - distance).label("similarity")
    statement = (
        select(DocumentChunk, Document.title, Document.source_type, similarity)
        .join(Document, Document.id == DocumentChunk.document_id)
        # Excludes chunks of outdated or failed documents.
        .where(Document.processing_status == "completed")
        # Postgres cannot reference a SELECT alias in WHERE, so the threshold is expressed
        # as its distance equivalent rather than as `similarity >= threshold`.
        .where(distance <= 1 - threshold)
        .order_by(distance)
        .limit(top_k)
    )
    return [tuple(row) for row in (await session.execute(statement)).all()]
