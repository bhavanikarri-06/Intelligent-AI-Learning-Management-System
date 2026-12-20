
import hashlib
import json
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from backend.app.schemas import TextChunk


EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSIONS = 384
EMBEDDING_BATCH_SIZE = 32

VECTOR_STORE_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "embeddings.npz"
)

USER_VECTOR_STORE_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "users"
)

logger = logging.getLogger(__name__)


class EmbeddingModel(Protocol):
    def encode(
        self,
        sentences: list[str],
        *,
        batch_size: int,
        show_progress_bar: bool,
        convert_to_numpy: bool,
    ) -> NDArray[np.float32]: ...


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk_id: str
    filename: str
    page_number: int
    chunk_text: str
    embedding: NDArray[np.float32]


class EmbeddingModelLoadError(RuntimeError):
    pass


class EmbeddingGenerationError(RuntimeError):
    pass


class EmbeddingService:
    def __init__(
        self,
        model_loader: Callable[[], EmbeddingModel] | None = None,
        store_path: Path | None = None,
    ) -> None:
        self._model_loader = model_loader
        self._model: EmbeddingModel | None = None

        self._model_lock = Lock()
        self._encode_lock = Lock()
        self._records_lock = Lock()
        self._save_lock = Lock()

        self._store_path = (
            Path(store_path)
            if store_path is not None
            else VECTOR_STORE_PATH
        )

        self._records: dict[str, EmbeddedChunk] = {}

        self._load_store()

    def embed_chunks(
        self,
        chunks: Sequence[TextChunk],
    ) -> list[EmbeddedChunk]:

        non_empty_chunks = [
            chunk for chunk in chunks
            if chunk.chunk_text.strip()
        ]

        if not non_empty_chunks:
            return []

        model = self._get_model()

        try:
            with self._encode_lock:
                raw_embeddings = model.encode(
                    [chunk.chunk_text for chunk in non_empty_chunks],
                    batch_size=EMBEDDING_BATCH_SIZE,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                )
        except Exception as exc:
            raise EmbeddingGenerationError(
                "The PDF text embeddings could not be generated."
            ) from exc

        try:
            vectors = np.asarray(
                raw_embeddings,
                dtype=np.float32,
            )
        except (TypeError, ValueError) as exc:
            raise EmbeddingGenerationError(
                "The embedding model returned invalid vectors."
            ) from exc

        if vectors.ndim == 1 and len(non_empty_chunks) == 1:
            vectors = vectors.reshape(1, -1)

        if (
            vectors.ndim != 2
            or vectors.shape[0] != len(non_empty_chunks)
        ):
            raise EmbeddingGenerationError(
                "The embedding model returned an unexpected number of vectors."
            )

        if vectors.shape[1] != EMBEDDING_DIMENSIONS:
            raise EmbeddingGenerationError(
                "The embedding model returned an unexpected vector dimension."
            )

        if not np.isfinite(vectors).all():
            raise EmbeddingGenerationError(
                "The embedding model returned non-finite vector values."
            )

        records = [
            EmbeddedChunk(
                chunk_id=chunk.chunk_id,
                filename=chunk.filename,
                page_number=chunk.page_number,
                chunk_text=chunk.chunk_text,
                embedding=np.array(
                    vector,
                    dtype=np.float32,
                    copy=True,
                ),
            )
            for chunk, vector in zip(
                non_empty_chunks,
                vectors,
                strict=True,
            )
        ]

        with self._records_lock:
            uploaded_filenames = {
                chunk.filename for chunk in non_empty_chunks
            }

            self._records = {
                chunk_id: record
                for chunk_id, record in self._records.items()
                if record.filename not in uploaded_filenames
            }

            self._records.update(
                (record.chunk_id, record)
                for record in records
            )

            stored_vectors = len(self._records)

        self._save_store()

        logger.info(
            "User PDF embedding store updated: pid=%d "
            "added_vectors=%d stored_vectors=%d",
            os.getpid(),
            len(records),
            stored_vectors,
        )

        return records

    def embed_query(
        self,
        text: str,
    ) -> NDArray[np.float32]:

        model = self._get_model()

        try:
            with self._encode_lock:
                raw_embedding = model.encode(
                    [text],
                    batch_size=EMBEDDING_BATCH_SIZE,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                )
        except Exception as exc:
            raise EmbeddingGenerationError(
                "The search query embedding could not be generated."
            ) from exc

        try:
            vectors = np.asarray(
                raw_embedding,
                dtype=np.float32,
            )
        except (TypeError, ValueError) as exc:
            raise EmbeddingGenerationError(
                "The embedding model returned an invalid query vector."
            ) from exc

        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)

        if vectors.shape != (1, EMBEDDING_DIMENSIONS):
            raise EmbeddingGenerationError(
                "The embedding model returned an unexpected query vector."
            )

        if not np.isfinite(vectors).all():
            raise EmbeddingGenerationError(
                "The embedding model returned non-finite query values."
            )

        return np.array(
            vectors[0],
            dtype=np.float32,
            copy=True,
        )

    def get_stored_embeddings(
        self,
    ) -> tuple[EmbeddedChunk, ...]:

        with self._records_lock:
            return tuple(self._records.values())

    def _load_store(self) -> None:

        if not self._store_path.exists():
            return

        try:
            with np.load(
                self._store_path,
                allow_pickle=False,
            ) as data:

                metadata = json.loads(
                    str(data["metadata"].item())
                )

                vectors = np.asarray(
                    data["embeddings"],
                    dtype=np.float32,
                )

            if vectors.shape != (
                len(metadata),
                EMBEDDING_DIMENSIONS,
            ):
                raise ValueError(
                    "Invalid stored embedding dimensions."
                )

            records = {}

            for item, vector in zip(
                metadata,
                vectors,
                strict=True,
            ):
                record = EmbeddedChunk(
                    chunk_id=item["chunk_id"],
                    filename=item["filename"],
                    page_number=item["page_number"],
                    chunk_text=item["chunk_text"],
                    embedding=vector.copy(),
                )

                records[record.chunk_id] = record

            with self._records_lock:
                self._records.update(records)

            logger.info(
                "Loaded %d user PDF embeddings.",
                len(records),
            )

        except Exception:
            logger.exception(
                "Could not load user PDF embeddings."
            )
            raise

    def _save_store(self) -> None:

        with self._save_lock:
            with self._records_lock:
                records = list(self._records.values())

            self._store_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            metadata = [
                {
                    "chunk_id": record.chunk_id,
                    "filename": record.filename,
                    "page_number": record.page_number,
                    "chunk_text": record.chunk_text,
                }
                for record in records
            ]

            vectors = (
                np.stack(
                    [record.embedding for record in records]
                ).astype(np.float32)
                if records
                else np.empty(
                    (0, EMBEDDING_DIMENSIONS),
                    dtype=np.float32,
                )
            )

            temp_path = self._store_path.with_name(
                f"{self._store_path.stem}.{os.getpid()}.tmp"
            )

            try:
                with temp_path.open("wb") as file:
                    np.savez_compressed(
                        file,
                        metadata=np.array(
                            json.dumps(metadata)
                        ),
                        embeddings=vectors,
                    )

                os.replace(
                    temp_path,
                    self._store_path,
                )

            finally:
                if temp_path.exists():
                    temp_path.unlink()

            logger.info(
                "Saved %d PDF embeddings.",
                len(records),
            )

    def _get_model(self) -> EmbeddingModel:

        with self._model_lock:
            if self._model is None:
                try:
                    self._model = self._load_model()
                except Exception as exc:
                    raise EmbeddingModelLoadError(
                        f"Could not load the {EMBEDDING_MODEL_NAME} model."
                    ) from exc

            return self._model

    def _load_model(self) -> EmbeddingModel:

        if self._model_loader is not None:
            return self._model_loader()

        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            EMBEDDING_MODEL_NAME
        )


_services: dict[str, EmbeddingService] = {}
_services_lock = Lock()


def _get_user_store_path(user_id: str | int) -> Path:

    normalized_user_id = str(user_id).strip()

    if not normalized_user_id:
        raise ValueError("A valid user ID is required.")

    user_hash = hashlib.sha256(
        normalized_user_id.encode("utf-8")
    ).hexdigest()

    return (
        USER_VECTOR_STORE_DIRECTORY
        / user_hash
        / "embeddings.npz"
    )


def get_embedding_service(
    user_id: str | int,
) -> EmbeddingService:

    normalized_user_id = str(user_id).strip()

    if not normalized_user_id:
        raise ValueError("A valid user ID is required.")

    with _services_lock:
        if normalized_user_id not in _services:
            store_path = _get_user_store_path(
                normalized_user_id
            )

            _services[normalized_user_id] = EmbeddingService(
                store_path=store_path
            )

        return _services[normalized_user_id]
