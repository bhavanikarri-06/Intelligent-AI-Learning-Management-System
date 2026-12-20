
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from backend.app.schemas import TextChunk
from backend.app.services.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EmbeddingGenerationError,
    EmbeddingModelLoadError,
    EmbeddingService,
)


class FakeEmbeddingModel:
    def __init__(
        self,
        dimensions: int = EMBEDDING_DIMENSIONS,
        fail: bool = False,
    ) -> None:
        self.encoded_batches: list[list[str]] = []
        self.dimensions = dimensions
        self.fail = fail
        self.encode_options: list[tuple[int, bool, bool]] = []

    def encode(
        self,
        sentences: list[str],
        *,
        batch_size: int,
        show_progress_bar: bool,
        convert_to_numpy: bool,
    ) -> np.ndarray:
        self.encoded_batches.append(sentences)
        self.encode_options.append(
            (batch_size, show_progress_bar, convert_to_numpy)
        )

        if self.fail:
            raise RuntimeError("model inference failed")

        return np.ones(
            (len(sentences), self.dimensions),
            dtype=np.float32,
        )


def make_chunk(
    chunk_id: str,
    text: str,
    page_number: int = 1,
) -> TextChunk:
    return TextChunk(
        chunk_id=chunk_id,
        filename="study.pdf",
        page_number=page_number,
        chunk_text=text,
    )


class TextEmbeddingTests(unittest.TestCase):

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.store_patcher = patch(
            "backend.app.services.embedding_service.VECTOR_STORE_PATH",
            Path(self.temp_dir.name) / "embeddings.npz",
        )
        self.store_patcher.start()
        self.addCleanup(self.store_patcher.stop)

    def test_embeddings_keep_chunk_metadata_and_load_model_once(self) -> None:
        model = FakeEmbeddingModel()
        loader_calls = 0

        def load_model() -> FakeEmbeddingModel:
            nonlocal loader_calls
            loader_calls += 1
            return model

        service = EmbeddingService(model_loader=load_model)

        first_chunk = make_chunk(
            "chunk-1", "Cell structure", page_number=2
        )
        second_chunk = TextChunk(
            chunk_id="chunk-2",
            filename="biology.pdf",
            page_number=3,
            chunk_text="Mitochondria",
        )
        empty_chunk = make_chunk("empty-chunk", " \n\t ")

        with self.assertLogs(
            "backend.app.services.embedding_service",
            level="INFO",
        ) as logs:
            first_result = service.embed_chunks(
                [first_chunk, empty_chunk]
            )
            second_result = service.embed_chunks([second_chunk])

        update_logs = [
            message
            for message in logs.output
            if "PDF embedding store updated" in message
        ]

        self.assertEqual(loader_calls, 1)
        self.assertEqual(
            model.encoded_batches,
            [["Cell structure"], ["Mitochondria"]],
        )
        self.assertEqual(
            model.encode_options,
            [(32, False, True), (32, False, True)],
        )
        self.assertEqual(
            len(first_result) + len(second_result),
            2,
        )

        self.assertIn(
            "added_vectors=1 stored_vectors=1",
            update_logs[0],
        )
        self.assertIn(
            "added_vectors=1 stored_vectors=2",
            update_logs[1],
        )

        stored = service.get_stored_embeddings()

        self.assertEqual(
            [
                (
                    record.chunk_id,
                    record.filename,
                    record.page_number,
                    record.chunk_text,
                )
                for record in stored
            ],
            [
                ("chunk-1", "study.pdf", 2, "Cell structure"),
                ("chunk-2", "biology.pdf", 3, "Mitochondria"),
            ],
        )

        self.assertTrue(
            all(
                record.embedding.shape == (EMBEDDING_DIMENSIONS,)
                and record.embedding.dtype == np.float32
                for record in stored
            )
        )

    def test_empty_chunks_are_skipped_without_loading_the_model(self) -> None:
        service = EmbeddingService(
            model_loader=lambda: self.fail(
                "model should not be loaded"
            )
        )

        result = service.embed_chunks(
            [make_chunk("empty", " \n\t ")]
        )

        self.assertEqual(result, [])
        self.assertEqual(service.get_stored_embeddings(), ())

    def test_model_loading_errors_are_reported(self) -> None:
        def load_model() -> FakeEmbeddingModel:
            raise RuntimeError("model files unavailable")

        service = EmbeddingService(model_loader=load_model)

        with self.assertRaises(EmbeddingModelLoadError):
            service.embed_chunks(
                [make_chunk("chunk-1", "A study note.")]
            )

    def test_model_inference_errors_are_reported(self) -> None:
        service = EmbeddingService(
            model_loader=lambda: FakeEmbeddingModel(fail=True)
        )

        with self.assertRaises(EmbeddingGenerationError):
            service.embed_chunks(
                [make_chunk("chunk-1", "A study note.")]
            )

    def test_unexpected_embedding_dimensions_are_rejected(self) -> None:
        service = EmbeddingService(
            model_loader=lambda: FakeEmbeddingModel(dimensions=12)
        )

        with self.assertRaises(EmbeddingGenerationError):
            service.embed_chunks(
                [make_chunk("chunk-1", "A study note.")]
            )

        self.assertEqual(service.get_stored_embeddings(), ())


if __name__ == "__main__":
    unittest.main()
