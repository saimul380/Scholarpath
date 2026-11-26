import os
import warnings

# Cosmetic only: set before huggingface_hub / tqdm are imported anywhere.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
warnings.filterwarnings("ignore", message="IProgress not found.*")
