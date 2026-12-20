import pymupdf


MAX_PDF_SIZE_BYTES = 10 * 1024 * 1024


class PDFProcessingError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


def extract_pdf_page_text(content: bytes) -> list[str]:
    if not content:
        raise PDFProcessingError(400, "The uploaded file is empty.")
    if not content.startswith(b"%PDF-"):
        raise PDFProcessingError(400, "The uploaded file is not a valid PDF.")

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass:
                raise PDFProcessingError(
                    422,
                    "Password-protected PDFs are not supported.",
                )
            if document.page_count == 0:
                raise PDFProcessingError(422, "The PDF contains no pages.")
            page_texts = [page.get_text("text").strip() for page in document]
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFProcessingError(400, "The PDF is invalid or could not be opened.") from exc

    if not any(page_texts):
        raise PDFProcessingError(422, "The PDF contains no extractable text.")
    return page_texts
