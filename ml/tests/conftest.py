import sys
from pathlib import Path

import pytest

ML_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_DIR))

from training_data import config, llm, pipeline  # noqa: E402


@pytest.fixture
def work(tmp_path, monkeypatch):
    work_dir, processed = tmp_path / "work", tmp_path / "processed"
    monkeypatch.setattr(config, "WORK_DIR", work_dir)
    monkeypatch.setattr(config, "PROCESSED_DIR", processed)
    monkeypatch.setattr(llm, "USAGE_FILE", work_dir / "llm_usage.json")
    monkeypatch.setattr(pipeline, "W", work_dir)
    for name, file in {
        "CARDS": "cards.jsonl", "ASSIGNMENT": "assignment.json", "PAIRS": "pairs.jsonl",
        "LINKS": "links.jsonl", "REJECTED": "rejected.jsonl", "CANDIDATES": "candidates.jsonl",
        "TRIPLETS": "triplets.jsonl", "REVIEW": "review.csv", "DECISIONS": "review_decisions.json",
        "MANUAL_RESOLVED": "manual_pairs.jsonl", "COMBOS": "combos.jsonl",
    }.items():
        monkeypatch.setattr(pipeline, name, work_dir / file)
    return work_dir
