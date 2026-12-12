import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.dataset import clean as C
from gitskills.dataset.ingest import read_jsonl

utf8_stdio()
t0 = time.time()
parsed = list(read_jsonl(ROOT / "data/interim/parsed.jsonl"))
set_aside = []
kept, removed, summary, duplicates = C.clean(parsed, set_aside)

random.seed(11)
L = ["# Step 3 - Clean report", "",
     f"- Skills in: **{len(parsed):,}**",
     f"- Skills kept: **{len(kept):,}**",
     f"- Skills removed: **{len(removed):,}**",
     f"- Of the removed, **{len(duplicates):,} near-duplicates** and **{len(set_aside):,} stubs / test or vendor folders / "
     "malware samples** are still kept in the search database (`duplicates.jsonl`, `set_aside.jsonl`); "
     "the search page shows them only when ticked under \"Why it was set aside\"", "",
     "## Removed, by reason", "", "| Reason | Count | Rule |", "|---|---|---|"]
rules = {
    "stub": f"body under {C.STUB_MAX_CHARS} characters",
    "test_or_vendor_path": "inside a tests / fixtures / node_modules / site-packages folder",
    "malicious_sample": "inside a malware / malicious sample folder",
    "duplicate": f"body at least {int(C.DUP_JACCARD*100)}% identical to a better copy (kept for search, hidden by default)",
}
for reason, n in sorted(summary["removed_by_reason"].items(), key=lambda x: -x[1]):
    L.append(f"| {reason} | {n:,} | {rules.get(reason, '')} |")

for reason in rules:
    items = [r for r in removed if r["reason"] == reason]
    if not items:
        continue
    L += ["", f"### Samples removed as `{reason}` (check for mistakes)", ""]
    for r in random.sample(items, min(8, len(items))):
        extra = f" -> kept copy: `{r['duplicate_of']}`" if r["duplicate_of"] else ""
        L.append(f"- `{r['repo']}/{r['path']}` ({r['body_chars']} chars, {r['stars']} stars) {r['detail']}{extra}")
        L.append(f"  - starts with: {r['preview'][:110]!r}")

dups = sorted((p for p in kept if p["duplicate_count"]), key=lambda p: -p["duplicate_count"])[:10]
L += ["", "## Skills with the most duplicate copies removed", "", "| Kept skill | Copies removed |", "|---|---|"]
for p in dups:
    L.append(f"| `{p['repo']}` / {p['name']} | {p['duplicate_count']} |")

bulk = Counter({p["repo"]: p["repo_skill_count"] for p in kept if p["bulk_repo"]})
L += ["", f"## Bulk repositories (flagged, not removed): {summary['bulk_repos']} repos, "
      f"{summary['skills_in_bulk_repos']:,} skills", "", "| Repo | Skills kept |", "|---|---|"]
for repo, n in bulk.most_common(12):
    L.append(f"| `{repo}` | {n} |")

names = Counter(p["name"].lower() for p in kept)
L += ["", "## Same name, different skill (all kept)", "", "| Name | Versions |", "|---|---|"]
for nm, n in names.most_common(8):
    L.append(f"| {nm} | {n} |")

report = "\n".join(L) + "\n"
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs/dataset_clean_report.md").write_text(report, encoding="utf-8")
(ROOT / "data/processed").mkdir(parents=True, exist_ok=True)
(ROOT / "data/processed/clean_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
with (ROOT / "data/processed/clean.jsonl").open("w", encoding="utf-8") as fh:
    for p in kept:
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
with (ROOT / "data/processed/duplicates.jsonl").open("w", encoding="utf-8") as fh:
    for p in duplicates:
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
with (ROOT / "data/processed/set_aside.jsonl").open("w", encoding="utf-8") as fh:
    for p in set_aside:
        fh.write(json.dumps(p, ensure_ascii=False) + "\n")
with (ROOT / "data/interim/removed.jsonl").open("w", encoding="utf-8") as fh:
    for r in removed:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")

print(report)
print(f"Step 3 clean finished OK in {time.time()-t0:.1f}s")
