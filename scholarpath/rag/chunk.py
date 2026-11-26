"""Cut text units into overlapping chunks that keep their page, heading and document metadata."""
from __future__ import annotations

from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from scholarpath.config import CHUNK_OVERLAP, CHUNK_SIZE
from scholarpath.rag.loader import Unit
from scholarpath.rag.types import Chunk, DocSource


def make_chunks(src: DocSource, units: list[Unit], retrieved: Optional[str] = None,
                size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap,
                                              separators=["\n\n", "\n", ". ", " ", ""])
    chunks: list[Chunk] = []
    for unit in units:
        for piece in splitter.split_text(unit.text):
            piece = piece.strip()
            if len(piece) < 40:               # skip crumbs such as a lone page number
                continue
            chunks.append(Chunk(
                chunk_id=f"{src.doc_id}:{len(chunks)}", doc_id=src.doc_id, text=piece, title=src.title, url=src.url,
                doc_type=src.doc_type, country=src.country, programme_ids=list(src.programme_ids),
                page=unit.page, section=unit.section, retrieved=retrieved))
    return chunks
