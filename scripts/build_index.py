"""Read raw_docs/, chunk, embed and save the index to .state/index (plain files that every program loads into its own in-memory Qdrant).

    uv run python scripts/build_index.py

The first run downloads the embedding model (about 130 MB). Re-run it whenever raw_docs/ or data/doc_sources.json changes.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scholarpath.rag.ingest import build_index

index, report = build_index()
print(f"{'doc_id':24} {'status':12} chunks")
for r in report:
    print(f"{r['doc_id']:24} {r['status']:12} {r['chunks']}")
print(f"\nIndex holds {index.count()} chunks.")
missing = [r["doc_id"] for r in report if r["status"] != "indexed"]
if missing:
    print("Not indexed:", ", ".join(missing))
