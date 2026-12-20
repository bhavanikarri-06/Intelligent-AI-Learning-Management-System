# Retrieval-augmented generation

PDF page text is chunked with filename and page metadata, embedded in memory,
and searched with a normalized inner-product FAISS index. `POST /api/rag/chat`
returns the tutor answer and the exact retrieved passages with their source
filename and page number. The index is constructed from the current in-memory
embedding records for each search; uploaded PDFs are not persisted.
