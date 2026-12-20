import unittest

from backend.app.schemas import PDFPageText
from backend.app.services.chunking_service import (
    CHUNK_SIZE_CHARS,
    chunk_pdf_pages,
    split_text_into_chunks,
)


class TextChunkingTests(unittest.TestCase):
    def test_short_text_returns_one_non_empty_chunk(self) -> None:
        chunks = split_text_into_chunks("  A short study note.  ")

        self.assertEqual(chunks, ["A short study note."])

    def test_long_text_is_split_with_context_overlap(self) -> None:
        text = " ".join(f"topic{index:04d}" for index in range(600))

        chunks = split_text_into_chunks(text)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk and len(chunk) <= CHUNK_SIZE_CHARS for chunk in chunks))
        self.assertIn(chunks[0][-100:], chunks[1])

    def test_page_chunks_keep_filename_and_page_number(self) -> None:
        pages = [
            PDFPageText(page_number=1, text="First page " * 300),
            PDFPageText(page_number=2, text="Second page text."),
        ]

        chunks = chunk_pdf_pages("study.pdf", pages)

        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(chunk.filename == "study.pdf" for chunk in chunks))
        self.assertEqual({chunk.page_number for chunk in chunks}, {1, 2})
        self.assertEqual(chunks[-1].chunk_text, "Second page text.")
        self.assertEqual(len({chunk.chunk_id for chunk in chunks}), len(chunks))

    def test_empty_text_returns_no_chunks(self) -> None:
        self.assertEqual(split_text_into_chunks(""), [])
        self.assertEqual(split_text_into_chunks(" \n\t "), [])


if __name__ == "__main__":
    unittest.main()
