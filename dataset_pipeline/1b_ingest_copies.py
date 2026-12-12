"""Adds only the exact copies (step 1c) to data you already built, without re-running the whole of step 1.

    python dataset_pipeline/1b_ingest_copies.py /path/to/agent_skills_sample.db
    python dataset_pipeline/2_clean.py
    python search_app/1_build_index.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.dataset.ingest import ingest_copies

utf8_stdio()
if len(sys.argv) != 2:
    sys.exit("Usage: python dataset_pipeline/1b_ingest_copies.py <path to agent_skills_sample.db>")
out = ROOT / "data/interim/copies.jsonl"
print(f"{ingest_copies(sys.argv[1], out):,} exact copies -> {out}")
