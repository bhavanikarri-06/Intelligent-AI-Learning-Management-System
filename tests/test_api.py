import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.schemas import TextChunk
from backend.app.services.pdf_service import MAX_PDF_SIZE_BYTES
from backend.app.services.gemini_service import (
    GeminiNotConfiguredError,
    GeminiServiceError,
)
from backend.app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EmbeddingGenerationError,
    EmbeddingModelLoadError,
)


class FakeEmbeddingService:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.records: list[SimpleNamespace] = []

    def embed_chunks(self, chunks: list[TextChunk]) -> list[SimpleNamespace]:
        if self.error is not None:
            raise self.error
        embedded_chunks = [
            SimpleNamespace(embedding=[0.0] * EMBEDDING_DIMENSIONS)
            for chunk in chunks
            if chunk.chunk_text.strip()
        ]
        self.records.extend(embedded_chunks)
        return embedded_chunks

    def get_stored_embeddings(self) -> tuple[SimpleNamespace, ...]:
        return tuple(self.records)