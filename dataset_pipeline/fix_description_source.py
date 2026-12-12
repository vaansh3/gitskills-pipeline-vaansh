import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fixed_total = 0
for rel in ("data/interim/parsed.jsonl", "data/processed/clean.jsonl", "data/processed/duplicates.jsonl"):
    path = ROOT / rel
    if not path.exists():
        continue
    out, fixed = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if (r.get("description_source") == "frontmatter" and r.get("description")
                    and "description" not in (r.get("frontmatter_keys") or [])):
                r["description_source"] = "database"
                fixed += 1
            out.append(json.dumps(r, ensure_ascii=False))
    if fixed:
        shutil.copy(path, str(path) + ".bak")
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{rel}: {fixed} record(s) relabelled")
    if rel.endswith("parsed.jsonl"):
        fixed_total = fixed

stats = ROOT / "data/interim/phase1_stats.json"
if stats.exists() and fixed_total:
    d = json.loads(stats.read_text(encoding="utf-8"))
    d["desc_frontmatter"] = d.get("desc_frontmatter", 0) - fixed_total
    d["desc_database"] = d.get("desc_database", 0) + fixed_total
    shutil.copy(stats, str(stats) + ".bak")
    stats.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("phase1_stats.json updated")
