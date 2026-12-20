
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend.app.services.embedding_service as embedding_module

from backend.app.schemas import TextChunk
from backend.app.services.embedding_service import (
    EmbeddingService,
)


class SimpleEmbeddingModel:

    def encode(
        self,
        sentences,
        *,
        batch_size,
        show_progress_bar,
        convert_to_numpy,
    ):
        import numpy as np

        vectors = np.zeros(
            (len(sentences), 384),
            dtype=np.float32,
        )

        for index, sentence in enumerate(sentences):
            if "user a" in sentence.lower():
                vectors[index, 0] = 1.0
            else:
                vectors[index, 1] = 1.0

        return vectors


class UserEmbeddingIsolationTests(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.directory = Path(self.temp_directory.name)

        self.directory_patcher = patch.object(
            embedding_module,
            "USER_VECTOR_STORE_DIRECTORY",
            self.directory,
        )
        self.directory_patcher.start()

        self.services_patcher = patch.dict(
            embedding_module._services,
            {},
            clear=True,
        )
        self.services_patcher.start()

    def tearDown(self):
        self.services_patcher.stop()
        self.directory_patcher.stop()
        self.temp_directory.cleanup()

    def create_service(self, user_id):
        store_path = embedding_module._get_user_store_path(
            user_id
        )

        return EmbeddingService(
            model_loader=SimpleEmbeddingModel,
            store_path=store_path,
        )

    def test_each_user_has_separate_storage_path(self):

        user_a_path = embedding_module._get_user_store_path(
            "user-a"
        )

        user_b_path = embedding_module._get_user_store_path(
            "user-b"
        )

        self.assertNotEqual(
            user_a_path,
            user_b_path,
        )

    def test_users_cannot_access_each_others_pdf_chunks(self):

        user_a_service = self.create_service("user-a")

        user_b_service = self.create_service("user-b")

        user_a_service.embed_chunks(
            [
                TextChunk(
                    chunk_id="same-id",
                    filename="notes.pdf",
                    page_number=1,
                    chunk_text="Private information belonging to User A.",
                )
            ]
        )

        user_b_service.embed_chunks(
            [
                TextChunk(
                    chunk_id="same-id",
                    filename="notes.pdf",
                    page_number=1,
                    chunk_text="Private information belonging to User B.",
                )
            ]
        )

        user_a_records = user_a_service.get_stored_embeddings()

        user_b_records = user_b_service.get_stored_embeddings()

        self.assertEqual(len(user_a_records), 1)
        self.assertEqual(len(user_b_records), 1)

        self.assertEqual(
            user_a_records[0].chunk_text,
            "Private information belonging to User A.",
        )

        self.assertEqual(
            user_b_records[0].chunk_text,
            "Private information belonging to User B.",
        )

    def test_user_embeddings_persist_in_separate_stores(self):

        user_a_service = self.create_service("user-a")

        user_b_service = self.create_service("user-b")

        user_a_service.embed_chunks(
            [
                TextChunk(
                    chunk_id="a1",
                    filename="notes.pdf",
                    page_number=1,
                    chunk_text="Private information belonging to User A.",
                )
            ]
        )

        user_b_service.embed_chunks(
            [
                TextChunk(
                    chunk_id="b1",
                    filename="notes.pdf",
                    page_number=1,
                    chunk_text="Private information belonging to User B.",
                )
            ]
        )

        reloaded_user_a = self.create_service("user-a")

        reloaded_user_b = self.create_service("user-b")

        self.assertEqual(
            reloaded_user_a.get_stored_embeddings()[0].chunk_text,
            "Private information belonging to User A.",
        )

        self.assertEqual(
            reloaded_user_b.get_stored_embeddings()[0].chunk_text,
            "Private information belonging to User B.",
        )


if __name__ == "__main__":
    unittest.main()
