from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from gitskills.dataset.clean import BULK_REPO_MIN
from gitskills.dataset.ingest import read_jsonl

import sys as _sys
import time as _time
_T0 = _time.time()


def _say(msg):
    print(f"[{_time.time() - _T0:8.0f}s] {msg}", file=_sys.stderr, flush=True)


FTS_BODY_LIMIT = None  # index the whole body: no cut-off, so words at the very end of a long skill are found
_CJK = re.compile(r"([぀-ヿ㐀-鿿가-힯])")

# Slim layout: the text of a skill is stored ONCE, in skills_base. An exact copy is a small row there
# (its own repo, stars, licence ...) with NULL text and a source_id; the view `skills` (the name the search
# engine has always read) fills the copy's text in from the skill it copies. The full-text index keeps no
# second copy of the text (external content = the view), but still indexes every row, copies included, so
# the rankings and result sets are the ones the full layout gives.
SCHEMA = """
CREATE TABLE skills_base(
  id INTEGER PRIMARY KEY, repo TEXT, path TEXT, name TEXT, description TEXT,
  tags TEXT, headings TEXT, body TEXT, content TEXT,
  stars INTEGER, forks INTEGER, license TEXT, language TEXT,
  has_scripts INTEGER, has_references INTEGER, bulk_repo INTEGER,
  body_chars INTEGER, duplicate_count INTEGER, also_in TEXT,
  pushed_at TEXT, frontmatter_status TEXT,
  n_files INTEGER DEFAULT 0, n_files_included INTEGER DEFAULT 0, n_dirs INTEGER DEFAULT 0,
  is_duplicate INTEGER DEFAULT 0, duplicate_of TEXT DEFAULT '',
  risk TEXT DEFAULT '', risky INTEGER DEFAULT 0, risk_cat TEXT DEFAULT '',
  status TEXT DEFAULT 'kept', source_id INTEGER
);
CREATE VIEW skills AS
SELECT b.id, b.repo, b.path,
  COALESCE(b.name, o.name) AS name, COALESCE(b.description, o.description) AS description,
  COALESCE(b.tags, o.tags) AS tags, COALESCE(b.headings, o.headings) AS headings,
  COALESCE(b.body, o.body) AS body, COALESCE(b.content, o.content) AS content,
  b.stars, b.forks, b.license, b.language, b.has_scripts, b.has_references, b.bulk_repo,
  b.body_chars, b.duplicate_count, b.also_in, b.pushed_at, b.frontmatter_status,
  b.n_files, b.n_files_included, b.n_dirs, b.is_duplicate, b.duplicate_of,
  b.risk, b.risky, b.risk_cat, b.status, b.source_id
FROM skills_base b LEFT JOIN skills_base o ON o.id = b.source_id;
CREATE TABLE skill_files(
  skill_id INTEGER, name TEXT, size INTEGER, content TEXT, is_dir INTEGER DEFAULT 0
);
CREATE VIRTUAL TABLE skills_fts USING fts5(
  name, description, tags, headings, body,
  content = 'skills', content_rowid = 'id',
  tokenize = 'porter unicode61 remove_diacritics 2'
);
"""

# Built after all rows are in (building an index once on loaded data is far faster than keeping it up to date
# row by row, which on a huge table means constantly re-reading and re-writing index pages).
INDEXES = """
CREATE INDEX idx_skills_stars ON skills_base(stars);
CREATE INDEX idx_skills_license ON skills_base(license);
CREATE INDEX idx_skills_language ON skills_base(language);
CREATE INDEX idx_skills_dup ON skills_base(is_duplicate);
CREATE INDEX idx_skills_risky ON skills_base(risky);
CREATE INDEX idx_skills_status ON skills_base(status);
CREATE INDEX idx_skills_source ON skills_base(source_id);
"""
FILES_INDEX = "CREATE INDEX IF NOT EXISTS idx_files_skill ON skill_files(skill_id)"

SKILL_COLUMNS = (
    "id", "repo", "path", "name", "description", "tags", "headings", "body", "content",
    "stars", "forks", "license", "language", "has_scripts", "has_references", "bulk_repo",
    "body_chars", "duplicate_count", "also_in", "pushed_at", "frontmatter_status",
    "is_duplicate", "duplicate_of", "status",
)


def cjk_space(text: str) -> str:
    return _CJK.sub(r" \1 ", text or "")


def norm_license(lic: str | None) -> str:
    lic = (lic or "").strip()
    if not lic:
        return "None"
    return "Unclear" if lic.upper() == "NOASSERTION" else lic


def build_index(clean_path, ingested_path, db_path, siblings_path=None, duplicates_path=None,
                set_aside_path=None, copies_path=None) -> int:
    """Every skill goes in, each with a `status`: kept, near_duplicate, stub, test_or_vendor, malware, or
    exact_copy. Exact copies have no text of their own in the source database, so each one borrows the text,
    files and safety verdict of the kept skill with the same file hash. The search page shows only 'kept'
    unless the person ticks other statuses."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.create_function("cjk_space", 1, cjk_space, deterministic=True)
    # Bulk-load settings. A build that is interrupted is simply run again, so the rollback journal and the
    # per-commit disk syncs are not needed. The page cache is the big one: SQLite's default is 2 MB, which for
    # a database of tens of GB means almost every page touched is read from (and written back to) the disk.
    import os
    cache_gb = float(os.environ.get("GS_CACHE_GB", "1"))
    con.execute("PRAGMA journal_mode = OFF")
    con.execute("PRAGMA synchronous = OFF")
    con.execute("PRAGMA temp_store = MEMORY")
    con.execute(f"PRAGMA cache_size = -{int(cache_gb * 1024 * 1024)}")
    try:
        con.executescript(SCHEMA)
    except sqlite3.OperationalError as e:
        raise SystemExit(f"This Python's SQLite has no FTS5 support ({e}). "
                         "Install Python from python.org or Homebrew.")

    _say("reading the original SKILL.md texts")
    originals = {(r["repo_full_name"], r["path"]): r["content"] for r in read_jsonl(ingested_path)}
    _say(f"read {len(originals):,} texts")
    rows = [dict(r, status="kept") for r in read_jsonl(clean_path)]
    if duplicates_path and Path(duplicates_path).exists():
        rows += [dict(d, is_duplicate=True, status="near_duplicate") for d in read_jsonl(duplicates_path)]
    if set_aside_path and Path(set_aside_path).exists():
        rows += list(read_jsonl(set_aside_path))
    # a skill's id is its position in this list (1, 2, 3, ...), so every id is known before anything is written
    ids = {(p["repo"], p["path"]): i for i, p in enumerate(rows, 1)}
    by_sha: dict[str, int] = {}
    for i, p in enumerate(rows, 1):
        if p.get("file_sha"):
            by_sha.setdefault(p["file_sha"], i)  # kept rows come first, so a kept skill is the one copies borrow from

    # Script and reference files first, counting them per skill as they go by, so each skill row can be written
    # once with its counts (updating them afterwards would rewrite every row, text included).
    counts: dict[int, list[int]] = {}
    if siblings_path and Path(siblings_path).exists():
        _say("adding script and reference files")
        n_sib = 0
        for r in read_jsonl(siblings_path):
            n_sib += 1
            if n_sib % 1_000_000 == 0:
                _say(f"  files read: {n_sib:,}")
            sid = ids.get((r["repo"], r["path"]))
            if sid is not None:
                is_dir = int(r.get("kind") == "dir")
                con.execute("INSERT INTO skill_files VALUES (?,?,?,?,?)",
                            (sid, r["name"], r["size"], r["content"], is_dir))
                c3 = counts.setdefault(sid, [0, 0, 0])   # files, folders, files whose content is included
                if is_dir:
                    c3[1] += 1
                else:
                    c3[0] += 1
                    if r["content"] is not None:
                        c3[2] += 1
    con.execute(FILES_INDEX)

    # Which repositories are "bulk" for the copies: a repository holding many skills (kept plus exact copies).
    copies = []
    if copies_path and Path(copies_path).exists():
        copies = [c for c in read_jsonl(copies_path) if by_sha.get(c.get("file_sha")) is not None]
    import collections
    per_repo = collections.Counter(p["repo"] for p in rows if p.get("status") == "kept")
    per_repo.update(c["repo"] for c in copies)
    bulk_repos = {r for r, k in per_repo.items() if k >= BULK_REPO_MIN}

    insert_sql = (f"INSERT INTO skills_base({', '.join(SKILL_COLUMNS)}, n_files, n_dirs, n_files_included) "
                  f"VALUES ({', '.join('?' * (len(SKILL_COLUMNS) + 3))})")
    n = 0
    _say(f"inserting {len(rows):,} skills")
    for p in rows:
        tags = ", ".join(p.get("tags") or [])
        if p.get("category"):
            tags = (tags + ", " + p["category"]).strip(", ")
        headings = " | ".join(s["title"] for s in p.get("sections", []))
        content = originals.get((p["repo"], p["path"])) or p["body"]
        n += 1
        if n % 200_000 == 0:
            _say(f"  skills inserted: {n:,}")
        status = p.get("status") or ("near_duplicate" if p.get("is_duplicate") else "kept")
        con.execute(insert_sql, (
            n, p["repo"], p["path"], p["name"], p["description"], tags, headings,
            p["body"], content, p["stars"], p["forks"], norm_license(p["license"]),
            p["language"] or "", int(bool(p["has_scripts"])), int(bool(p["has_references"])),
            int(bool(p.get("bulk_repo"))), p["body_chars"], p.get("duplicate_count", 0),
            ", ".join(p.get("also_in", [])), p.get("pushed_at"), p["frontmatter_status"],
            int(status != "kept"), p.get("duplicate_of") or "", status, *counts.get(n, (0, 0, 0))))
        con.execute(
            "INSERT INTO skills_fts(rowid, name, description, tags, headings, body) VALUES (?,?,?,?,?,?)",
            (n, cjk_space(p["name"]), cjk_space(p["description"]), cjk_space(tags),
             cjk_space(headings), cjk_space(p["body"][:FTS_BODY_LIMIT])))

    n_copies = 0
    if copies_path and Path(copies_path).exists():
        _say("adding exact copies")
        for c in copies:
            src = by_sha[c["file_sha"]]
            n_copies += 1
            n += 1
            if n_copies % 200_000 == 0:
                _say(f"  copies added: {n_copies:,}")
            # No text of its own: name, description, tags, headings, body and content stay NULL and the view
            # `skills` reads them from the original (source_id). The search index still gets a row for the copy.
            orig = rows[src - 1]
            con.execute(
                "INSERT INTO skills_base(id, repo, path, name, description, tags, headings, body, content, stars, forks, "
                "license, language, has_scripts, has_references, bulk_repo, body_chars, duplicate_count, also_in, "
                "pushed_at, frontmatter_status, is_duplicate, duplicate_of, status, source_id, "
                "n_files, n_dirs, n_files_included) "
                "SELECT ?, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL, ?, ?, ?, ?, has_scripts, "
                "has_references, ?, body_chars, 0, '', ?, frontmatter_status, 1, ?, 'exact_copy', ?, "
                "n_files, n_dirs, n_files_included "
                "FROM skills_base WHERE id = ?",
                (n, c["repo"], c["path"], c.get("stars") or 0, c.get("forks") or 0, norm_license(c.get("license")),
                 c.get("language") or "", int(c["repo"] in bulk_repos), c.get("pushed_at"),
                 orig["repo"] + "/" + orig["path"], src, src))
            con.execute("INSERT INTO skills_fts(rowid, name, description, tags, headings, body) "
                        "SELECT ?, cjk_space(name), cjk_space(description), cjk_space(tags), cjk_space(headings), "
                        "cjk_space(body) FROM skills_base WHERE id = ?", (n, src))
        n_orphans = sum(1 for c in read_jsonl(copies_path)) - n_copies
        if n_orphans:
            print(f"Note: {n_orphans:,} copies had no matching kept skill (same file hash) and were left out.")
    _say("building the indexes")
    con.executescript(INDEXES)

    # free the big in-memory tables before the scan workers are forked, so no worker copies them
    rows = originals = by_sha = ids = copies = counts = bulk_repos = per_repo = None
    import gc
    gc.collect()
    _say("saving the index, then the safety scan")
    con.commit()  # everything inserted so far is safe on disk before the long scan (and visible to its workers)
    nflag = store_risk(con, reset=False)
    _say(f"safety scan done: {nflag:,} flagged; building the filter table")
    add_filter_table(con)
    _say("optimizing the search index")
    con.execute("INSERT INTO skills_fts(skills_fts) VALUES('optimize')")
    con.commit()
    con.close()
    return n


FILTER_COLUMNS = ("status", "stars", "license", "language", "has_scripts", "has_references", "bulk_repo",
                  "is_duplicate", "risky", "risk_cat")
_FILTER_TEXT = {"status", "license", "language", "risk_cat"}


def add_filter_table(con) -> int:
    """A small table with only the columns the search filters use (status, stars, licence, language, safety verdict...).

    The search engine checks its filters here instead of in the big table: in the big table each of those columns sits
    after the full text, so checking a filter would read the whole text of every match. Safe to run again (it is
    rebuilt). Works on the slim layout (skills_base) and the older one (skills)."""
    t = "skills_base" if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skills_base'").fetchone() else "skills"
    have = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
    cols = [c for c in FILTER_COLUMNS if c in have]
    defs = ", ".join(f"{c} {'TEXT' if c in _FILTER_TEXT else 'INTEGER'}" for c in cols)
    con.execute("DROP TABLE IF EXISTS skills_filter")
    con.execute(f"CREATE TABLE skills_filter(id INTEGER PRIMARY KEY, {defs})")
    con.execute(f"INSERT INTO skills_filter(id, {', '.join(cols)}) SELECT id, {', '.join(cols)} FROM {t} ORDER BY id")
    con.commit()
    return con.execute("SELECT COUNT(*) FROM skills_filter").fetchone()[0]


RISK_SEP = "\n"


_SCAN_DB = None
_SCAN_TABLE = "skills"
_SCAN_HAS_SRC = False


def _scan_init(db, table, has_src):
    global _SCAN_DB, _SCAN_TABLE, _SCAN_HAS_SRC
    _SCAN_DB, _SCAN_TABLE, _SCAN_HAS_SRC = db, table, has_src


def _scan_chunk(span):
    """Scan the skills whose id is in [lo, hi] (one worker, its own read-only connection)."""
    import collections
    from .risk import scan_skill
    lo, hi = span
    c = sqlite3.connect(f"file:{_SCAN_DB}?mode=ro", uri=True)
    try:
        files = collections.defaultdict(list)
        for sid, name, content in c.execute(
                "SELECT skill_id, name, content FROM skill_files WHERE skill_id BETWEEN ? AND ? "
                "AND is_dir = 0 AND content IS NOT NULL ORDER BY skill_id, rowid", (lo, hi)):
            files[sid].append((name, content))
        out = []
        for sid, name, desc, path, content in c.execute(
                f"SELECT id, name, description, path, content FROM {_SCAN_TABLE} WHERE id BETWEEN ? AND ?"
                + (" AND source_id IS NULL" if _SCAN_HAS_SRC else "") + " ORDER BY id", (lo, hi)):
            found = scan_skill(name or "", desc or "", path or "", content or "", files.get(sid, ()))
            if found:
                out.append((sid, found))
        return out
    finally:
        c.close()


def store_risk(con, reset: bool = True, workers: int | None = None, chunk: int = 2000) -> int:
    """Scan every skill (SKILL.md and its included files) once and save the verdict in the table,
    so searches never have to scan at query time. Returns how many skills are flagged.

    reset=False is for a freshly built index, where every verdict column still has its default, so the
    full-table rewrite that clears them first (the slowest step on a big database) is skipped.
    workers > 1 scans in parallel: each worker reads its own id range through a read-only connection
    (so the rows must be committed first), and the verdicts are the same ones the single-process scan gives."""
    import collections
    import os
    from .risk import scan_skill, categories
    # Slim databases keep the rows in skills_base (and `skills` is a view); older ones have a real `skills` table.
    t = "skills_base" if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'skills_base'").fetchone() else "skills"
    cols = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
    if "risk" not in cols:
        con.execute(f"ALTER TABLE {t} ADD COLUMN risk TEXT DEFAULT ''")
    if "risky" not in cols:
        con.execute(f"ALTER TABLE {t} ADD COLUMN risky INTEGER DEFAULT 0")
    if "risk_cat" not in cols:
        con.execute(f"ALTER TABLE {t} ADD COLUMN risk_cat TEXT DEFAULT ''")
    con.execute(f"CREATE INDEX IF NOT EXISTS idx_skills_risky ON {t}(risky)")
    has_src = "source_id" in cols
    if workers is None:
        workers = int(os.environ.get("GS_RISK_WORKERS", "1"))
    flagged: dict[int, list[str]] = {}
    if workers > 1:
        import multiprocessing
        if "fork" not in multiprocessing.get_all_start_methods():
            return store_risk(con, reset=reset, workers=1)  # no fork on this system: scan in one process
        con.commit()  # the workers read the committed rows
        db = con.execute("PRAGMA database_list").fetchone()[2]
        hi = con.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0]
        spans = [(a, min(a + chunk - 1, hi)) for a in range(1, hi + 1, chunk)]
        with multiprocessing.get_context("fork").Pool(workers, initializer=_scan_init, initargs=(db, t, has_src)) as pool:
            for part in pool.imap_unordered(_scan_chunk, spans):
                for sid, found in part:
                    flagged[sid] = found
    else:
        files = collections.defaultdict(list)
        for sid, name, content in con.execute("SELECT skill_id, name, content FROM skill_files "
                                              "WHERE is_dir = 0 AND content IS NOT NULL"):
            files[sid].append((name, content))
        for sid, name, desc, path, content in con.execute(
                f"SELECT id, name, description, path, content FROM {t}" + (" WHERE source_id IS NULL" if has_src else "")):
            found = scan_skill(name or "", desc or "", path or "", content or "", files.get(sid, ()))
            if found:
                flagged[sid] = found
    if reset:
        con.execute(f"UPDATE {t} SET risk = '', risky = 0, risk_cat = ''")
    verdicts = {k: (RISK_SEP.join(v), ",".join(categories(v))) for k, v in flagged.items()}
    con.executemany(f"UPDATE {t} SET risk = ?, risky = 1, risk_cat = ? WHERE id = ?",
                    [(r, c, k) for k, (r, c) in verdicts.items()])
    if has_src:  # an exact copy is the same text, so it has the same verdict as the skill it copies
        if reset:
            con.execute(f"UPDATE {t} SET "
                        f"risk = (SELECT o.risk FROM {t} o WHERE o.id = {t}.source_id), "
                        f"risky = (SELECT o.risky FROM {t} o WHERE o.id = {t}.source_id), "
                        f"risk_cat = (SELECT o.risk_cat FROM {t} o WHERE o.id = {t}.source_id) "
                        "WHERE source_id IS NOT NULL")
        else:  # fresh build: only the copies of a flagged skill change, and source_id is indexed
            con.executemany(f"UPDATE {t} SET risk = ?, risky = 1, risk_cat = ? WHERE source_id = ?",
                            [(r, c, k) for k, (r, c) in verdicts.items()])
    con.commit()
    return len(flagged)
