"""Durable run storage on a private Hugging Face dataset repo.

    python -m research.hub push [paths...]      # default: research/out research/kg research/annotation
    python -m research.hub pull <path-in-repo> [dest]

The token is supplied by the environment (HF_TOKEN or the sandbox proxy); it is
never written into the repo.  Every push is a commit, so runs are versioned.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

REPO = os.environ.get("HUB_REPO", "nuwansmed/sinhala-ayurveda-research")
ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ["research/out", "research/kg", "research/annotation"]


def api():
    return HfApi()


def ensure():
    api().create_repo(REPO, repo_type="dataset", private=True, exist_ok=True)


def push(paths=None, msg=None):
    ensure()
    a = api()
    for p in paths or DEFAULT:
        src = ROOT / p
        if src.is_dir():
            a.upload_folder(repo_id=REPO, repo_type="dataset", folder_path=str(src), path_in_repo=p,
                            commit_message=msg or f"sync {p}")
        elif src.exists():
            a.upload_file(repo_id=REPO, repo_type="dataset", path_or_fileobj=str(src), path_in_repo=p,
                          commit_message=msg or f"sync {p}")
        print("pushed", p, flush=True)


def pull(pattern, dest=None):
    return snapshot_download(REPO, repo_type="dataset", allow_patterns=[pattern + "*"], local_dir=dest or str(ROOT))


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["push"]
    push(rest) if cmd == "push" else pull(*rest)
