
import logging
import os

import numpy as np

from backend.app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EmbeddedChunk,
    get_embedding_service,
)


logger = logging.getLogger(__name__)

TOP_K = 4


class FAISSUnavailableError(RuntimeError):
    pass


def retrieve_relevant_chunks(
    question: str,
    user_id: str | int,
) -> list[EmbeddedChunk]:

    embedding_service = get_embedding_service(user_id)

    records = embedding_service.get_stored_embeddings()

    logger.info(
        "Starting user PDF retrieval: pid=%d "
        "user_id_hash=%s stored_vectors=%d",
        os.getpid(),
        "present",
        len(records),
    )

    if not records:
        logger.warning(
            "No PDF embeddings found for the authenticated user."
        )
        return []

    try:
        import faiss

    except (ImportError, OSError) as exc:
        logger.error(
            "FAISS is unavailable for PDF passage retrieval."
        )

        raise FAISSUnavailableError(
            "FAISS is required to search uploaded PDF passages."
        ) from exc

    query_vector = embedding_service.embed_query(question)

    vectors = np.ascontiguousarray(
        np.vstack(
            [record.embedding for record in records]
        ),
        dtype=np.float32,
    )

    vector_norms = np.linalg.norm(
        vectors,
        axis=1,
        keepdims=True,
    )

    np.divide(
        vectors,
        vector_norms,
        out=vectors,
        where=vector_norms != 0,
    )

    query_norm = float(
        np.linalg.norm(query_vector)
    )

    if query_norm:
        query_vector = query_vector / query_norm

    query = np.ascontiguousarray(
        query_vector.reshape(
            1,
            EMBEDDING_DIMENSIONS,
        ),
        dtype=np.float32,
    )

    index = faiss.IndexFlatIP(
        EMBEDDING_DIMENSIONS
    )

    index.add(vectors)

    scores, row_ids = index.search(
        query,
        min(TOP_K, len(records)),
    )

    matches = [
        (records[int(row_id)], float(score))
        for row_id, score in zip(
            row_ids[0],
            scores[0],
            strict=True,
        )
        if 0 <= int(row_id) < len(records)
    ]

    logger.info(
        "User PDF retrieval completed: matches=%d",
        len(matches),
    )

    return [
        record
        for record, _ in matches
    ]
