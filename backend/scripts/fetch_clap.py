"""Download the pinned CLAP model into a Hugging Face cache (Task 11: run at image build).

The running app then loads it with HF_HUB_OFFLINE=1 and never contacts the Hub. Only
the pinned revision, and only safetensors weights (never pickled .bin files).

    HF_HOME=/app/hf uv run python scripts/fetch_clap.py /app/hf/hub
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run from anywhere

from huggingface_hub import snapshot_download  # noqa: E402

from app.core.config import Settings  # noqa: E402

PATTERNS = ["*.json", "*.safetensors", "*.txt"]  # config, tokenizer, processor, weights


def fetch(settings: Settings, cache_dir: Path) -> Path:
    """Download `settings.clap_model_id` at its pinned revision into `cache_dir`."""
    return Path(
        snapshot_download(
            repo_id=settings.clap_model_id,
            revision=settings.clap_model_revision,
            cache_dir=cache_dir,
            allow_patterns=PATTERNS,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: fetch_clap.py HF_HUB_CACHE_DIR")
    print(fetch(Settings(), Path(sys.argv[1])))
