"""Download the official documents listed in data/doc_sources.json into raw_docs/ (git-ignored).

    uv run python scripts/fetch_docs.py            # fetch what is missing
    uv run python scripts/fetch_docs.py --force    # fetch everything again

The files stay on your machine for local indexing only. Do not commit or republish them.
If a site refuses the download, open the URL in your browser, save the page (Ctrl+S) or the PDF, and name the file
raw_docs/<doc_id>.html or raw_docs/<doc_id>.pdf (the doc_id is in the table this script prints).
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scholarpath.config import RAW_DOCS_DIR
from scholarpath.rag.ingest import file_for, load_manifest
from scholarpath.rag.loader import looks_blocked

HEADERS = {"User-Agent": "Mozilla/5.0 (ScholarPath student project; local indexing only)",
           "Accept": "text/html,application/pdf,*/*"}


def fetch(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", "")


def main(force: bool) -> int:
    RAW_DOCS_DIR.mkdir(exist_ok=True)
    failed = 0
    print(f"{'doc_id':24} result")
    for src in load_manifest():
        existing = file_for(src)
        if existing and not force:
            print(f"{src.doc_id:24} already have {existing.name}")
            continue
        try:
            data, ctype = fetch(src.url)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            failed += 1
            print(f"{src.doc_id:24} FAILED ({e}). Save it by hand as raw_docs/{src.doc_id}.html or .pdf: {src.url}")
            continue
        is_pdf = data[:5] == b"%PDF-" or "pdf" in ctype.lower()
        if not is_pdf and looks_blocked(data.decode("utf-8", errors="replace")):
            failed += 1
            print(f"{src.doc_id:24} BLOCKED (the site returned a bot-check page). Save it by hand as "
                  f"raw_docs/{src.doc_id}.html or .pdf: {src.url}")
            continue
        path = RAW_DOCS_DIR / f"{src.doc_id}.{'pdf' if is_pdf else 'html'}"
        path.write_bytes(data)
        path.with_suffix(".meta.json").write_text(json.dumps(
            {"url": src.url, "retrieved": date.today().isoformat(), "sha256": hashlib.sha256(data).hexdigest()}, indent=2))
        print(f"{src.doc_id:24} saved {path.name} ({len(data) // 1024} KB)")
    print("\nDone." if not failed else f"\n{failed} download(s) failed: save those by hand, then run build_index.py.")
    return 0


if __name__ == "__main__":
    sys.exit(main("--force" in sys.argv))
