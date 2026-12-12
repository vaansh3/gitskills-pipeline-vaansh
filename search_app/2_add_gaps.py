"""Adds every row of the release that the index does not have yet (files with no text) as 'Empty text', so that
the number in the page header equals the number of rows in the release.

    python search_app/2_add_gaps.py /path/to/agent_skills_release.db
    python search_app/2_add_gaps.py /path/to/agent_skills_release.db /path/to/skills.db     # another database file

Run it once after 1_build_index.py. Running it again changes nothing."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.search.gaps import add_gaps

utf8_stdio()
if len(sys.argv) not in (2, 3):
    sys.exit("Usage: python search_app/2_add_gaps.py <path to the release .db> [<path to skills.db>]")
db = Path(sys.argv[2]) if len(sys.argv) == 3 else ROOT / "data/processed/skills.db"
if not db.exists():
    sys.exit(f"Not found: {db}")
res = add_gaps(db, sys.argv[1])
sys.exit(0 if res["match"] else 1)
