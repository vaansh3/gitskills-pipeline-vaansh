"""Make the search database account for EVERY row of the release.

The ingest step keeps only skills that come with text. A file the release lists without text (never fetched, or
empty), and an exact copy whose original has no text, therefore never reach the index. This step adds each of them
as an 'Empty text' entry (found by name and repository, like SpecMine's Empty text), so the number shown in the
page header is the number of rows in the release, and nothing is missing without being shown.

It only adds rows and is safe to run again: a file that is already in the database is skipped."""
from __future__ import annotations

import posixpath
import sqlite3
import time
from pathlib import Path

from .index import cjk_space, norm_license

SOURCE_QUERY = """
SELECT a.repo_full_name, a.path, a.filename, a.file_sha, a.name, a.description, a.dedup_primary,
       a.has_scripts, a.has_references, r.stars, r.forks, r.language, r.license, r.pushed_at
FROM artifacts a
LEFT JOIN repos r ON r.full_name = a.repo_full_name
ORDER BY a.repo_full_name, a.path
"""


def _say(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def add_gaps(db_path, source_db) -> dict:
    db = sqlite3.connect(db_path)
    db.create_function("cjk_space", 1, cjk_space, deterministic=True)
    t = "skills_base" if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skills_base'").fetchone() else "skills"
    # immutable: the release is never written while this runs, and skipping its locking/-shm file avoids hangs on
    # shared cluster filesystems (WAL-mode databases on GPFS). Only valid for a release whose -wal file is empty.
    src = sqlite3.connect(f"file:{source_db}?mode=ro&immutable=1", uri=True)

    source_total = src.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0]
    primaries = src.execute("SELECT COUNT(*) FROM artifacts WHERE dedup_primary = 1").fetchone()[0]
    before = db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    _say(f"release: {source_total:,} rows ({primaries:,} originals, {source_total - primaries:,} exact copies); database: {before:,} rows")

    have = {(r, p) for r, p in db.execute(f"SELECT repo, path FROM {t}")}
    next_id = db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0] + 1
    cols = ("id, repo, path, name, description, tags, headings, body, content, stars, forks, license, language, "
            "has_scripts, has_references, bulk_repo, body_chars, duplicate_count, also_in, pushed_at, "
            "frontmatter_status, is_duplicate, duplicate_of, status")
    marks = ", ".join("?" * 24)
    added = added_originals = 0
    # if the database has the small filter table, keep it in step with the rows added here
    fcols = [r[1] for r in db.execute("PRAGMA table_info(skills_filter)") if r[1] != "id"]
    for (repo, path, filename, sha, name, desc, primary, scripts, refs, stars, forks, lang, lic, pushed) in src.execute(SOURCE_QUERY):
        if (repo, path) in have:
            continue
        folder = posixpath.basename(posixpath.dirname(path or "")) or (filename or path or "")
        nm = (name or "").strip() or folder
        ds = desc or ""
        db.execute(f"INSERT INTO {t}({cols}) VALUES ({marks})", (
            next_id, repo, path, nm, ds, "", "", "", "", stars or 0, forks or 0, norm_license(lic), lang or "",
            int(bool(scripts)), int(bool(refs)), 0, 0, 0, "", pushed, "none", 1, "", "empty_text"))
        db.execute("INSERT INTO skills_fts(rowid, name, description, tags, headings, body) VALUES (?, cjk_space(?), cjk_space(?), '', '', '')",
                   (next_id, nm, ds))
        if fcols:
            cl = ", ".join(fcols)
            db.execute(f"INSERT OR REPLACE INTO skills_filter(id, {cl}) SELECT id, {cl} FROM {t} WHERE id = ?", (next_id,))
        next_id += 1
        added += 1
        added_originals += 1 if primary else 0
    db.execute("CREATE TABLE IF NOT EXISTS release_meta(key TEXT PRIMARY KEY, value TEXT)")
    after = db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    for k, v in (("source_total", source_total), ("source_originals", primaries), ("source_copies", source_total - primaries),
                 ("empty_text_added", added), ("empty_text_originals", added_originals)):
        db.execute("INSERT OR REPLACE INTO release_meta VALUES (?, ?)", (k, str(v)))
    db.commit()
    ok = after == source_total
    _say(f"added {added:,} 'Empty text' rows ({added_originals:,} originals with no text, {added - added_originals:,} copies of them)")
    _say(f"database now has {after:,} rows; the release has {source_total:,}  ->  " + ("MATCH" if ok else f"DIFFERENT by {after - source_total:+,}"))
    src.close()
    db.close()
    return {"source_total": source_total, "database_total": after, "added": added, "match": ok}
