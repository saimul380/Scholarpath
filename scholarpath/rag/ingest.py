"""Manifest -> downloaded files -> chunks -> Qdrant index."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Optional

from scholarpath.config import DOC_SOURCES_FILE, INDEX_DIR, RAW_DOCS_DIR
from scholarpath.rag.chunk import make_chunks
from scholarpath.rag.index import DocIndex, Embedder
from scholarpath.rag.loader import looks_blocked, read_file
from scholarpath.rag.types import Chunk, DocSource


def load_manifest(path: Path = DOC_SOURCES_FILE) -> list[DocSource]:
    return [DocSource(**r) for r in json.loads(path.read_text(encoding="utf-8"))]


def file_for(src: DocSource, raw_dir: Path = RAW_DOCS_DIR) -> Optional[Path]:
    if not raw_dir.exists():
        return None
    for p in sorted(raw_dir.glob(f"{src.doc_id}.*")):
        if p.suffix.lower() in (".pdf", ".html", ".htm", ".txt", ".md"):
            return p
    return None


def retrieved_for(path: Path) -> str:
    meta = path.with_suffix(".meta.json")
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8"))["retrieved"]
        except (KeyError, ValueError):
            pass
    return date.fromtimestamp(path.stat().st_mtime).isoformat()


def build_chunks(manifest: list[DocSource], raw_dir: Path = RAW_DOCS_DIR) -> tuple[list[Chunk], list[dict]]:
    chunks: list[Chunk] = []
    report: list[dict] = []
    for src in manifest:
        path = file_for(src, raw_dir)
        if path is None:
            report.append({"doc_id": src.doc_id, "status": "MISSING FILE", "chunks": 0})
            continue
        units = read_file(path)
        if looks_blocked(" ".join(u.text for u in units)):
            report.append({"doc_id": src.doc_id, "status": "BLOCKED PAGE", "chunks": 0, "file": path.name,
                           "fix": f"delete raw_docs/{path.name}, open {src.url} in your browser and save the real page by hand"})
            continue
        part = make_chunks(src, units, retrieved=retrieved_for(path))
        chunks += part
        status = "indexed" if part else "NO TEXT FOUND (scanned PDF or empty page?)"
        report.append({"doc_id": src.doc_id, "status": status, "chunks": len(part), "file": path.name})
    return chunks, report


def build_index(embedder: Optional[Embedder] = None, index_dir: Optional[Path] = INDEX_DIR,
                manifest: Optional[list[DocSource]] = None, raw_dir: Path = RAW_DOCS_DIR) -> tuple[DocIndex, list[dict]]:
    if embedder is None:
        from scholarpath.rag.index import FastEmbedder
        embedder = FastEmbedder()
    chunks, report = build_chunks(manifest if manifest is not None else load_manifest(), raw_dir)
    if index_dir is not None:
        index_dir.mkdir(parents=True, exist_ok=True)
    index = DocIndex(embedder, path=str(index_dir) if index_dir else None)
    index.build(chunks)
    return index, report
