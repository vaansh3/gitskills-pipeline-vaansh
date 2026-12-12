"""Adds the small filter table to a search database that was built without it, so searches are fast on a big database.

    python search_app/3_add_filter_table.py                         # data/processed/skills.db
    python search_app/3_add_filter_table.py /path/to/skills.db      # another database file

1_build_index.py already does this, so you only need this for a database built earlier. It reads the whole table once
(a few minutes for millions of skills; run it on a fast disk), changes no data, and is safe to run again."""
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.search.index import add_filter_table

utf8_stdio()
db = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/processed/skills.db"
if not db.exists():
    sys.exit(f"Not found: {db}")
con = sqlite3.connect(db)
con.execute("PRAGMA journal_mode = OFF")
con.execute("PRAGMA synchronous = OFF")
con.execute("PRAGMA cache_size = -1000000")
t0 = time.time()
n = add_filter_table(con)
total = con.execute("SELECT COUNT(*) FROM " + (
    "skills_base" if con.execute("SELECT 1 FROM sqlite_master WHERE name='skills_base' AND type='table'").fetchone() else "skills")).fetchone()[0]
con.close()
print(f"filter table: {n:,} rows for {total:,} skills in {time.time() - t0:.0f}s  ->  " + ("OK" if n == total else "DIFFERENT"))
sys.exit(0 if n == total else 1)
