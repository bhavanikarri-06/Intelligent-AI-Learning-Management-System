from uuid import uuid4

from backend.app.schemas import PDFPageText, TextChunk


CHUNK_SIZE_CHARS = 2_000
CHUNK_OVERLAP_CHARS = 400


def split_text_into_chunks(text: str) -> list[str]:
    content = text.strip()
    if not content:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(content):
        hard_end = min(start + CHUNK_SIZE_CHARS, len(content))
        end = hard_end

        if hard_end < len(content):
            minimum_end = start + CHUNK_SIZE_CHARS // 2
            boundary = max(
                content.rfind(" ", minimum_end, hard_end),
                content.rfind("\n", minimum_end, hard_end),
            )
            if boundary >= minimum_end:
                end = boundary

        chunk_text = content[start:end].strip()
        if chunk_text:
            chunks.append(chunk_text)
        if end >= len(content):
            break

        next_start = max(start + 1, end - CHUNK_OVERLAP_CHARS)
        if next_start < end and not content[next_start - 1].isspace():
            word_boundary = next(
                (index for index in range(next_start, end) if content[index].isspace()),
                None,
            )
            if word_boundary is not None:
                next_start = word_boundary + 1
        while next_start < end and content[next_start].isspace():
            next_start += 1
        start = next_start

    return chunks


def chunk_pdf_pages(filename: str, pages: list[PDFPageText]) -> list[TextChunk]:
    chunks: list[TextChunk] = []
    for page in pages:
        for chunk_text in split_text_into_chunks(page.text):
            chunks.append(
                TextChunk(
                    chunk_id=uuid4().hex,
                    filename=filename,
                    page_number=page.page_number,
                    chunk_text=chunk_text,
                )
            )
    return chunks
