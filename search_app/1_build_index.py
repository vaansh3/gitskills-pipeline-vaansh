import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.search.index import build_index

utf8_stdio()

t0 = time.time()
db = ROOT / "data/processed/skills.db"
sib = ROOT / "data/interim/siblings.jsonl"
if not sib.exists():
    print("Note: data/interim/siblings.jsonl not found, so skill folders (scripts, references) will be missing.\n"
          "      Run  python dataset_pipeline/1_ingest_parse.py <database>  first to create it.")
dup = ROOT / "data/processed/duplicates.jsonl"
if not dup.exists():
    print("Note: data/processed/duplicates.jsonl not found, so the 'Include duplicates' option will be empty.\n"
          "      Run  python dataset_pipeline/2_clean.py  first to create it.")
aside = ROOT / "data/processed/set_aside.jsonl"
if not aside.exists():
    print("Note: data/processed/set_aside.jsonl not found, so stubs, test/vendor folders and malware samples will be missing.\n"
          "      Run  python dataset_pipeline/2_clean.py  first to create it.")
cop = ROOT / "data/interim/copies.jsonl"
if not cop.exists():
    print("Note: data/interim/copies.jsonl not found, so the exact copies from other repos will be missing.\n"
          "      Run  python dataset_pipeline/1_ingest_parse.py <database>  first to create it.")
n = build_index(ROOT / "data/processed/clean.jsonl", ROOT / "data/interim/ingested.jsonl", db, sib, dup, aside, cop)
print(f"Indexed {n:,} skills (kept, near-duplicates, set-aside and exact copies) -> {db}  ({db.stat().st_size/1e6:.0f} MB, {time.time()-t0:.1f}s)")
