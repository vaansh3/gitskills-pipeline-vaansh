from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

from gitskills.dataset.ingest import read_jsonl

CSV_COLUMNS = [
    "repo", "path", "name", "description", "stars", "license", "language",
    "has_scripts", "has_references", "bulk_repo", "body_chars", "extra_files", "local_file",
]


def write_text(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def safe_segment(seg: str) -> str:
    seg = re.sub(r'[<>:"|?*\\\x00-\x1f]', "_", seg).strip(" .")
    return (seg or "_")[:120]


def local_path(repo: str, path: str, seen: set[str]) -> str:
    owner, _, name = repo.partition("/")
    segs = [safe_segment(s) for s in path.split("/") if s not in ("", ".", "..")]
    if not segs:
        segs = ["SKILL.md"]
    base = [safe_segment(owner), safe_segment(name or "_")] + segs
    rel = "/".join(base)
    n = 1
    while rel.lower() in seen:
        n += 1
        stem, dot, ext = base[-1].rpartition(".")
        last = f"{stem}__{n}.{ext}" if dot else f"{base[-1]}__{n}"
        rel = "/".join(base[:-1] + [last])
    seen.add(rel.lower())
    return rel


def export_all(clean_path, ingested_path, out_dir, csv_path=None, siblings_path=None) -> int:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = {}
    for p in read_jsonl(clean_path):
        meta[(p["repo"], p["path"])] = {
            "repo": p["repo"], "path": p["path"], "name": p["name"],
            "description": p["description"], "stars": p["stars"],
            "license": p["license"] or "None", "language": p["language"],
            "has_scripts": int(bool(p["has_scripts"])),
            "has_references": int(bool(p["has_references"])),
            "bulk_repo": int(bool(p["bulk_repo"])), "body_chars": p["body_chars"],
        }

    seen: set[str] = set()
    rows = []
    for rec in read_jsonl(ingested_path):
        key = (rec["repo_full_name"], rec["path"])
        m = meta.get(key)
        if m is None:
            continue
        rel = local_path(rec["repo_full_name"], rec["path"], seen)
        target = out_dir / rel
        text = (rec.get("content") or "").encode("utf-8", "replace").decode("utf-8")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, text)
        except OSError:
            short = hashlib.sha1("/".join(key).encode()).hexdigest()[:12]
            rel = f"_long_paths/{short}/SKILL.md"
            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text(target, text)
        rows.append({**m, "extra_files": 0, "local_file": rel})

    if siblings_path and Path(siblings_path).exists():
        folder_of = {k: str(Path(r["local_file"]).parent) for k, r in
                     ((( r["repo"], r["path"]), r) for r in rows)}
        missing: dict[str, list[str]] = {}
        counts: dict[tuple, int] = {}
        for f in read_jsonl(siblings_path):
            key = (f["repo"], f["path"])
            folder = folder_of.get(key)
            if folder is None:
                continue
            segs = [safe_segment(x) for x in f["name"].replace("\\", "/").split("/") if x not in ("", ".", "..")]
            if not segs or "/".join(segs).lower() == "skill.md":
                continue
            rel_name = "/".join(segs)
            if f.get("kind") == "dir":
                missing.setdefault(folder, []).append(f"{rel_name}/   (sub-folder, contents not in dataset)")
                continue
            if f["content"] is None:
                missing.setdefault(folder, []).append(f"{rel_name}  ({f['size'] or 0:,} bytes)")
                continue
            t = out_dir / folder / rel_name
            try:
                t.parent.mkdir(parents=True, exist_ok=True)
                write_text(t, f["content"])
                counts[key] = counts.get(key, 0) + 1
            except OSError:
                pass
        for folder, lines in missing.items():
            (out_dir / folder / "_NOT_INCLUDED.txt").write_text(
                "These files belong to this skill but were not captured in the dataset.\n"
                "Get them from the skill's GitHub folder.\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
        for r in rows:
            r["extra_files"] = counts.get((r["repo"], r["path"]), 0)

    rows.sort(key=lambda r: (-r["stars"], r["repo"], r["path"]))
    csv_path = Path(csv_path) if csv_path else out_dir.parent / "skills_index.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)
