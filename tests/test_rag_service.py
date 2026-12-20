
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import backend.app.services.embedding_service as embedding_module
from backend.app.schemas import TextChunk
from backend.app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EmbeddingService,
)
from backend.app.services.rag_service import (
    get_embedding_service as get_rag_embedding_service,
    retrieve_relevant_chunks,
)
from backend.app.api.routes import (
    get_embedding_service as get_upload_embedding_service,
)


class TopicEmbeddingModel:
    def encode(
        self,
        sentences: list[str],
        *,
        batch_size: int,
        show_progress_bar: bool,
        convert_to_numpy: bool,
    ) -> np.ndarray:

        vectors = np.zeros(
            (len(sentences), EMBEDDING_DIMENSIONS),
            dtype=np.float32,
        )

        for index, sentence in enumerate(sentences):
            if "mitochondria" in sentence.lower():
                vectors[index, 1] = 1.0
            else:
                vectors[index, 0] = 1.0

        return vectors


class RAGRetrievalTests(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()

        self.store_directory = Path(self.temp_directory.name)

        self.store_path = (
            self.store_directory / "embeddings.npz"
        )

        self.shared_store_patcher = patch.object(
            embedding_module,
            "VECTOR_STORE_PATH",
            self.store_path,
        )
        self.shared_store_patcher.start()

        self.user_store_patcher = patch.object(
            embedding_module,
            "USER_VECTOR_STORE_DIRECTORY",
            self.store_directory,
        )
        self.user_store_patcher.start()

        self.services_patcher = patch.dict(
            embedding_module._services,
            {},
            clear=True,
        )
        self.services_patcher.start()

        self.user_id = "test-user-1"

    def tearDown(self) -> None:
        self.services_patcher.stop()
        self.user_store_patcher.stop()
        self.shared_store_patcher.stop()
        self.temp_directory.cleanup()

    def test_upload_and_rag_routes_use_the_same_process_store(self):

        upload_service = get_upload_embedding_service(
            self.user_id
        )

        rag_service = get_rag_embedding_service(
            self.user_id
        )

        self.assertIs(upload_service, rag_service)

    def test_faiss_returns_matching_chunk_with_its_pdf_metadata(self):

        service = EmbeddingService(
            model_loader=TopicEmbeddingModel,
        )

        service.embed_chunks(
            [
                TextChunk(
                    chunk_id="photosynthesis",
                    filename="plants.pdf",
                    page_number=2,
                    chunk_text=(
                        "Photosynthesis converts light into chemical energy."
                    ),
                ),
                TextChunk(
                    chunk_id="mitochondria",
                    filename="cells.pdf",
                    page_number=7,
                    chunk_text=(
                        "Mitochondria produce energy through respiration."
                    ),
                ),
            ]
        )

        with patch(
            "backend.app.services.rag_service.get_embedding_service",
            return_value=service,
        ):
            matches = retrieve_relevant_chunks(
                "What do mitochondria do?",
                self.user_id,
            )

        self.assertEqual(
            [
                (
                    match.filename,
                    match.page_number,
                    match.chunk_text,
                )
                for match in matches
            ],
            [
                (
                    "cells.pdf",
                    7,
                    "Mitochondria produce energy through respiration.",
                ),
                (
                    "plants.pdf",
                    2,
                    "Photosynthesis converts light into chemical energy.",
                ),
            ],
        )

    def test_empty_embedding_store_returns_no_sources(self):

        service = EmbeddingService(
            model_loader=TopicEmbeddingModel,
        )

        with patch(
            "backend.app.services.rag_service.get_embedding_service",
            return_value=service,
        ):
            matches = retrieve_relevant_chunks(
                "What do mitochondria do?",
                self.user_id,
            )

        self.assertEqual(matches, [])


if __name__ == "__main__":
    unittest.main()
