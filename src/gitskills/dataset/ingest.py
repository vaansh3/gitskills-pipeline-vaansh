from __future__ import annotations

import json
import sqlite3
from pathlib import Path

QUERY = """
SELECT a.repo_full_name, a.path, a.filename, a.location_class, a.file_sha,
       a.content, a.frontmatter_valid, a.name AS db_name,
       a.description AS db_description, a.body_chars,
       a.first_commit_at, a.last_commit_at, a.commit_count,
       a.sibling_count, a.has_scripts, a.has_references,
       r.stars, r.forks, r.language, r.license, r.pushed_at,
       r.description AS repo_description
FROM artifacts a
LEFT JOIN repos r ON r.full_name = a.repo_full_name
WHERE a.content_fetched = 1
  AND a.dedup_primary = 1
  AND a.content IS NOT NULL
  AND TRIM(a.content) <> ''
ORDER BY a.repo_full_name, a.path
"""


SIBLING_QUERY = """
SELECT s.repo_full_name, s.artifact_path, s.entry_name, s.entry_size, s.content, s.content_fetched, s.entry_type
FROM artifact_siblings s
JOIN artifacts a ON a.repo_full_name = s.repo_full_name AND a.path = s.artifact_path
WHERE s.entry_type IN ('file', 'dir') AND a.content_fetched = 1 AND a.dedup_primary = 1
ORDER BY s.repo_full_name, s.artifact_path, s.entry_name
"""


COPIES_QUERY = """
SELECT a.repo_full_name AS repo, a.path, a.location_class, a.file_sha,
       r.stars, r.forks, r.language, r.license, r.pushed_at
FROM artifacts a
LEFT JOIN repos r ON r.full_name = a.repo_full_name
WHERE a.dedup_primary = 0
ORDER BY a.repo_full_name, a.path
"""


def ingest_copies(db_path: str | Path, out_path: str | Path) -> int:
    """The skills the database marks as an exact copy of another one (same file hash).
    Their text is not stored in the database; the index borrows it from the copy that was kept."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for row in con.execute(COPIES_QUERY):
            rec = dict(row)
            rec["stars"] = rec["stars"] or 0
            rec["forks"] = rec["forks"] or 0
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    con.close()
    return n


def _utf8(text):
    return text.encode("utf-8", "replace").decode("utf-8") if isinstance(text, str) else text


def ingest_siblings(db_path: str | Path, out_path: str | Path) -> int:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for repo, path, name, size, content, fetched, kind in con.execute(SIBLING_QUERY):
            rec = {"repo": repo, "path": path, "name": _utf8(name), "size": size,
                   "content": _utf8(content) if kind == "file" and fetched == 1 and content is not None else None,
                   "kind": kind}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    con.close()
    return n


def ingest(db_path: str | Path, out_path: str | Path) -> int:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for row in con.execute(QUERY):
            fh.write(json.dumps(dict(row), ensure_ascii=False) + "\n")
            n += 1
    con.close()
    return n


def read_jsonl(path: str | Path):
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            yield json.loads(line)
