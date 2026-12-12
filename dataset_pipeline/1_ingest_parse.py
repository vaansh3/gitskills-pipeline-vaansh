import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.dataset.ingest import ingest, ingest_copies, ingest_siblings, read_jsonl
from gitskills.dataset.parse import parse_skill

utf8_stdio()
db = sys.argv[1]
ing = ROOT / "data/interim/ingested.jsonl"
par = ROOT / "data/interim/parsed.jsonl"

n = ingest(db, ing)
print(f"Step 1 ingest: {n:,} skills with content -> {ing}")

sib = ROOT / "data/interim/siblings.jsonl"
ns = ingest_siblings(db, sib)
print(f"Step 1b ingest: {ns:,} supporting files (scripts, references, ...) -> {sib}")

cop = ROOT / "data/interim/copies.jsonl"
nc = ingest_copies(db, cop)
print(f"Step 1c ingest: {nc:,} exact copies (same file as a kept skill, found in other repos) -> {cop}")

stats = Counter()
with par.open("w", encoding="utf-8") as fh:
    for rec in read_jsonl(ing):
        p = parse_skill(rec)
        stats["total"] += 1
        stats["fm_" + p["frontmatter_status"]] += 1
        stats["name_" + (p["name_source"] or "MISSING")] += 1
        stats["desc_" + p["description_source"]] += 1
        stats["has_sections"] += bool(p["sections"])
        stats["bad_unicode_fixed"] += p["bad_unicode"]
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")

print(f"Step 2 parse: {stats['total']:,} skills -> {par}")
for k in sorted(stats):
    print(f"  {k:24s} {stats[k]:>7,}")
(ROOT / "data/interim/phase1_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
print("Step 1-2 finished OK.")
