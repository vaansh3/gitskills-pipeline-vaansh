"""Add (or refresh) the stored safety scan on an existing skills.db, without rebuilding the index."""
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.search.index import store_risk

utf8_stdio()
db = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data/processed/skills.db"
if not db.exists():
    sys.exit(f"Not found: {db}")
t0 = time.time()
con = sqlite3.connect(db)
n = store_risk(con)
con.close()
print(f"Scanned and stored the safety check: {n:,} skills flagged ({time.time()-t0:.1f}s) -> {db}")
