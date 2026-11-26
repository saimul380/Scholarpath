"""A small Qdrant index with country / programme filters and a pluggable embedder.

Storage design (so notebooks, the chat script and the evaluation script can all run at the same time):

* The index is **saved as plain files** in one folder: chunks.jsonl, vectors.npy and meta.json.
* Every program that opens the index **loads those files into its own in-memory Qdrant** (a few thousand chunks load in under a
  second). There is no database folder to lock, so nothing blocks anything else.
* Files are replaced atomically, and every search checks meta.json: if another program rebuilt the index, this one reloads it.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol, Sequence

import numpy as np
from qdrant_client import QdrantClient, models

from scholarpath.config import EMBEDDING_DIM, EMBEDDING_MODEL, FASTEMBED_CACHE_DIR, RAG_MIN_SCORE, RAG_TOP_K
from scholarpath.rag.fusion import rrf
from scholarpath.rag.types import Chunk, Hit

COLLECTION = "scholarpath_docs"
FORMAT_VERSION = 1


class Embedder(Protocol):
    dim: int

    def embed_docs(self, texts: Sequence[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedder:
    """Free CPU embeddings. The first use downloads the model (about 130 MB); after that it works offline."""
    dim = EMBEDDING_DIM
    name = EMBEDDING_MODEL

    def __init__(self, model_name: str = EMBEDDING_MODEL):
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")   # Windows without Developer Mode: harmless
        from fastembed import TextEmbedding
        FASTEMBED_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.name = model_name
        self._model = TextEmbedding(model_name, cache_dir=str(FASTEMBED_CACHE_DIR))

    def embed_docs(self, texts):
        return [v.tolist() for v in self._model.embed(list(texts))]

    def embed_query(self, text):
        return next(iter(self._model.query_embed([text]))).tolist()


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def _replace(tmp: Path, final: Path, tries: int = 25) -> None:
    """Atomic replace. On Windows another program may have the file open for a moment, so retry briefly."""
    for attempt in range(tries):
        try:
            os.replace(tmp, final)
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(0.2)


class DocIndex:
    def __init__(self, embedder: Embedder, path: Optional[str | Path] = None):
        """path=None: in memory only (tests). A folder path: load the saved index from it, and save to it on build()."""
        self.embedder = embedder
        self.path = Path(path) if path else None
        self.client = QdrantClient(location=":memory:")
        self._count = 0
        self._loaded_stamp: Optional[str] = None
        if self.path:
            self._load_if_present()

    # ---- saving and loading ---------------------------------------------------------------------------------------
    @property
    def _meta_file(self) -> Optional[Path]:
        return self.path / "meta.json" if self.path else None

    def _stamp(self) -> Optional[str]:
        """Identifies the saved index version: the build time written in meta.json (None if there is no saved index)."""
        mf = self._meta_file
        try:
            return json.loads(mf.read_text(encoding="utf-8"))["built_at"] if mf and mf.exists() else None
        except (OSError, ValueError, KeyError):
            return None            # being replaced right now: keep what we have, look again on the next search

    def _populate(self, chunks: list[Chunk], vectors, batch: int = 128) -> None:
        if self.client.collection_exists(COLLECTION):
            self.client.delete_collection(COLLECTION)
        dim = len(vectors[0]) if len(chunks) else self.embedder.dim
        self.client.create_collection(COLLECTION, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))
        for i in range(0, len(chunks), batch):
            part = chunks[i:i + batch]
            self.client.upsert(COLLECTION, points=[
                models.PointStruct(id=_point_id(c.chunk_id), vector=[float(x) for x in v], payload=c.model_dump())
                for c, v in zip(part, vectors[i:i + batch])])
        self._count = len(chunks)

    def _save(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        tmp = {n: self.path / f"{n}.tmp" for n in ("chunks.jsonl", "vectors.npy", "meta.json")}
        tmp["chunks.jsonl"].write_text("\n".join(c.model_dump_json() for c in chunks), encoding="utf-8")
        with open(tmp["vectors.npy"], "wb") as f:
            np.save(f, vectors.astype(np.float32))
        tmp["meta.json"].write_text(json.dumps({
            "format": FORMAT_VERSION, "count": len(chunks), "dim": int(vectors.shape[1]) if len(chunks) else self.embedder.dim,
            "embedding_model": getattr(self.embedder, "name", "unknown"),
            "built_at": datetime.now(timezone.utc).isoformat()}, indent=2), encoding="utf-8")
        for name in ("chunks.jsonl", "vectors.npy", "meta.json"):     # meta last: readers look at it first
            _replace(tmp[name], self.path / name)

    def _load_if_present(self) -> bool:
        mf = self._meta_file
        if not mf or not mf.exists():
            return False
        for attempt in range(5):                                          # a rebuild may be replacing files right now
            try:
                meta = json.loads(mf.read_text(encoding="utf-8"))
                lines = (self.path / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
                chunks = [Chunk.model_validate_json(ln) for ln in lines if ln.strip()]
                vectors = np.load(self.path / "vectors.npy")
                if len(chunks) == len(vectors) == meta["count"]:
                    break
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.3)
        else:
            raise RuntimeError(f"The saved index in {self.path} is unreadable or half-written. Rebuild it (Notebook 3, section 2).")
        if meta.get("dim") != self.embedder.dim:
            raise RuntimeError(f"The saved index uses {meta.get('embedding_model')} ({meta.get('dim')} numbers per chunk) but this "
                               f"program embeds questions with {self.embedder.dim}. Rebuild the index (Notebook 3, section 2).")
        self._populate(chunks, vectors)
        self._loaded_stamp = self._stamp()
        return True

    def _maybe_reload(self) -> None:
        """If another program rebuilt the index since we loaded it, load the new one."""
        if self.path and self._stamp() not in (None, self._loaded_stamp):
            self._load_if_present()

    def reload(self) -> int:
        self._load_if_present()
        return self._count

    # ---- building -------------------------------------------------------------------------------------------------
    def build(self, chunks: list[Chunk], batch: int = 64) -> int:
        """Embed every chunk, (re)create the in-memory collection, and save the files if a folder was given."""
        vectors: list[list[float]] = []
        for i in range(0, len(chunks), batch):
            vectors += self.embedder.embed_docs([c.text for c in chunks[i:i + batch]])
        arr = np.array(vectors, dtype=np.float32).reshape(len(chunks), -1) if chunks else np.zeros((0, self.embedder.dim), np.float32)
        self._populate(chunks, arr)
        if self.path:
            self._save(chunks, arr)
            self._loaded_stamp = self._stamp()
        return len(chunks)

    def count(self) -> int:
        self._maybe_reload()
        return self._count

    # ---- searching ------------------------------------------------------------------------------------------------
    @staticmethod
    def _filter(country: Optional[str], programme_id: Optional[str], doc_types: Optional[Sequence[str]]):
        must = []
        if country:
            must.append(models.FieldCondition(key="country", match=models.MatchValue(value=country)))
        if doc_types:
            must.append(models.FieldCondition(key="doc_type", match=models.MatchAny(any=list(doc_types))))
        if programme_id:
            # a document about this programme, or a country-level document that names no programme
            must.append(models.Filter(should=[
                models.FieldCondition(key="programme_ids", match=models.MatchAny(any=[programme_id])),
                models.IsEmptyCondition(is_empty=models.PayloadField(key="programme_ids"))]))
        return models.Filter(must=must) if must else None

    def search(self, query: str, k: int = RAG_TOP_K, country: Optional[str] = None,
               programme_id: Optional[str] = None, doc_types: Optional[Sequence[str]] = None,
               min_score: float = RAG_MIN_SCORE) -> list[Hit]:
        self._maybe_reload()
        if not self.client.collection_exists(COLLECTION) or self._count == 0:
            return []
        res = self.client.query_points(
            COLLECTION, query=self.embedder.embed_query(query), limit=k, with_payload=True,
            query_filter=self._filter(country, programme_id, doc_types),
            score_threshold=min_score if min_score and min_score > 0 else None)   # 0 means: no floor, just the nearest
        return [Hit(chunk=Chunk(**p.payload), score=round(p.score, 4)) for p in res.points]

    def search_fused(self, queries: Sequence[str], k: int = RAG_TOP_K, country: Optional[str] = None,
                     programme_id: Optional[str] = None, doc_types: Optional[Sequence[str]] = None,
                     min_score: float = RAG_MIN_SCORE, per_query_k: int = 10) -> list[Hit]:
        """Search with every query, merge by reciprocal rank fusion, return the top k."""
        rankings, best = [], {}
        for q in queries:
            hits = self.search(q, k=per_query_k, country=country, programme_id=programme_id,
                               doc_types=doc_types, min_score=min_score)
            rankings.append([h.chunk.chunk_id for h in hits])
            for h in hits:
                if h.chunk.chunk_id not in best or h.score > best[h.chunk.chunk_id].score:
                    best[h.chunk.chunk_id] = h
        fused = rrf(rankings)
        order = sorted(fused, key=lambda cid: fused[cid], reverse=True)[:k]
        return [Hit(chunk=best[cid].chunk, score=best[cid].score, rrf=round(fused[cid], 5)) for cid in order]
