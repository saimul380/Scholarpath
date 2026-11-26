"""Settings and the assumptions the tools make. Change them here, in one place.

ASSUMPTIONS are not facts from official documents. Each one is shown to the
student when it affects an answer (the tools return it in their notes).
"""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# A record older than this gets a "verify on the official page" warning.
STALE_AFTER_DAYS = 90

# ASSUMPTION: a student should hold an English-test result this many days before
# a programme deadline (test booking + result time). Not an official rule.
ENGLISH_TEST_LEAD_DAYS = 45

# ASSUMPTION: CGPA is converted to a 4.0 scale linearly (cgpa / scale * 4).
# Universities use their own conversion tables; the answer says "estimated".
CGPA_CONVERSION_NOTE = "CGPA converted linearly to a 4.0 scale (estimate; universities use their own conversion)."

TARGET_COUNTRIES = ["IT", "DE", "AT", "NO", "DK", "US", "CA", "AU"]
TARGET_PROGRAMMES_PER_COUNTRY = 10
TARGET_SCHOLARSHIPS = 15


def today() -> date:
    return date.today()


# ---- RAG (Stage 4) -------------------------------------------------------------------------------------------
RAW_DOCS_DIR = ROOT / "raw_docs"          # downloaded official documents; git-ignored, never republished
INDEX_DIR = ROOT / ".state" / "index"      # the saved index (chunks, vectors, meta); git-ignored; shared safely by every program
DOC_SOURCES_FILE = DATA_DIR / "doc_sources.json"
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"  # free CPU model through fastembed (same as the course), 384 dimensions
EMBEDDING_DIM = 384
CHUNK_SIZE = 900          # characters per chunk
CHUNK_OVERLAP = 120
RAG_TOP_K = 8
# Cosine-similarity floor below which a passage is not shown to the model. bge-small scores almost everything
# between 0.5 and 0.8, so 0.40 cut nothing; 0.60 is a better start. Print the scores in Notebook 3 and tune it.
RAG_MIN_SCORE = 0.60
MAX_QUOTE_WORDS = 30      # a quote longer than this is not accepted as a citation

FASTEMBED_CACHE_DIR = ROOT / ".state" / "fastembed_cache"   # keep the model here, not in a Temp folder that gets cleaned

STATE_DIR = ROOT / ".state"                      # local databases: checkpoints, memory, vector index (git-ignored)
