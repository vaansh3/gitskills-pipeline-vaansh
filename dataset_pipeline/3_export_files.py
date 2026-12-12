import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.dataset.export import export_all

utf8_stdio()

out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/skills"
t0 = time.time()
n = export_all(ROOT / "data/processed/clean.jsonl", ROOT / "data/interim/ingested.jsonl", out,
               siblings_path=ROOT / "data/interim/siblings.jsonl")
print(f"Exported {n:,} skills (SKILL.md + their code files) to {out}")
print(f"Index (open in Excel): {out.parent / 'skills_index.csv'}   ({time.time()-t0:.1f}s)")
