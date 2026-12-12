"""Make a small test copy of a big source database: keeps 1 of every N repositories with all their files.

    python dataset_pipeline/0_make_slice.py <big database> <small database to create> <N>

Use it to try the whole pipeline on a slice (for example 1 in 100 repositories) before running the full database.
Exact copies whose original lives in a repository that was not kept are left out of the index (the pipeline reports them)."""
import sqlite3
import sys
import time
from pathlib import Path

if len(sys.argv) != 4:
    sys.exit(__doc__)
src, out, every = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
if not Path(src).exists():
    sys.exit(f"{src} not found")
if every < 1:
    sys.exit("N must be 1 or more")
if out.exists():
    out.unlink()
t0 = time.time()
con = sqlite3.connect(str(out))
con.execute("ATTACH DATABASE ? AS src", (str(src),))
tables = [r for r in con.execute("SELECT name, sql FROM src.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
for name, sql in tables:
    con.execute(sql)
names = {n for n, _ in tables}
for need in ("repos", "artifacts", "artifact_siblings"):
    if need not in names:
        sys.exit(f"table {need} not found: is this the GitSkills source database?")
con.execute("INSERT INTO repos SELECT * FROM src.repos WHERE rowid % ? = 0", (every,))
print(f"repos kept: {con.execute('SELECT COUNT(*) FROM repos').fetchone()[0]:,}", flush=True)
con.execute("INSERT INTO artifacts SELECT * FROM src.artifacts WHERE repo_full_name IN (SELECT full_name FROM repos)")
print(f"artifacts kept: {con.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0]:,}", flush=True)
con.execute("INSERT INTO artifact_siblings SELECT * FROM src.artifact_siblings WHERE repo_full_name IN (SELECT full_name FROM repos)")
print(f"siblings kept: {con.execute('SELECT COUNT(*) FROM artifact_siblings').fetchone()[0]:,}", flush=True)
if "mining_runs" in names:
    con.execute("INSERT INTO mining_runs SELECT * FROM src.mining_runs")
for (sql,) in list(con.execute("SELECT sql FROM src.sqlite_master WHERE type = 'index' AND sql IS NOT NULL")):
    try:
        con.execute(sql)
    except sqlite3.OperationalError:
        pass
con.commit()
con.close()
print(f"Slice written to {out} ({out.stat().st_size / 1e6:.0f} MB) in {time.time() - t0:.0f}s")
