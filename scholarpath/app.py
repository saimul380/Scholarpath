"""Assemble the real assistant: model + document index + memory + checkpoints. Used by the notebook, the CLI and FastAPI."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from scholarpath import llm
from scholarpath.config import INDEX_DIR, STATE_DIR
from scholarpath.graph import Assistant, Deps
from scholarpath.memory import MemoryStore
from scholarpath.records import load_costs, load_programmes, load_scholarships


def load_index():
    """The local Qdrant index built in Notebook 3, or None if it does not exist yet."""
    if not (INDEX_DIR / "meta.json").exists():
        return None
    from scholarpath.rag.index import DocIndex, FastEmbedder
    index = DocIndex(FastEmbedder(), path=str(INDEX_DIR))
    return index if index.count() else None


def make_assistant(user_id: str = "student", state_dir: Path = STATE_DIR, model=None, index="auto",
                   outbox_dir: Optional[Path] = None) -> Assistant:
    state_dir.mkdir(parents=True, exist_ok=True)
    deps = Deps(
        model=model if model is not None else llm.build_model(),
        index=load_index() if index == "auto" else index,
        store=MemoryStore(state_dir / "memory.sqlite"),
        programmes=load_programmes(), scholarships=load_scholarships(), costs=load_costs(),
        outbox_dir=outbox_dir or (state_dir.parent / "outbox"))
    return Assistant(deps, checkpoint_path=state_dir / "checkpoints.sqlite", user_id=user_id)
