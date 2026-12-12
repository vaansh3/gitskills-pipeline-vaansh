"""The small filter table makes searches fast on a big database; it must never change what a search returns."""
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gitskills.search import SkillSearch
from gitskills.search.index import add_filter_table
from test_search import engine  # noqa: F401  (the shared fixture)

QUERIES = ["pdf", "pdf extraction", "git commit", "zebra", "数据库", "word docx", "pdf -merge", '"pdf files"', "nothing-matches-this"]
FILTERS = [
    {},
    {"min_stars": 40},
    {"license": ["Apache-2.0"]},
    {"language": ["Python"]},
    {"hide_bulk": True},
    {"has_code": True},
    {"include_duplicates": True},
    {"status": ["kept", "exact_copy", "near_duplicate"]},
    {"risk": "hide"},
    {"fields": ["name"]},
]


def _two_copies(engine, tmp_path):
    """The same database twice: one with the filter table, one without (the older way)."""
    fast, slow = tmp_path / "fast.db", tmp_path / "slow.db"
    for p in (fast, slow):
        shutil.copy(engine.db_path, p)
    con = sqlite3.connect(fast); add_filter_table(con); con.close()           # (re)built, as for an older database
    con = sqlite3.connect(slow); con.execute("DROP TABLE IF EXISTS skills_filter"); con.commit(); con.close()
    a, b = SkillSearch(fast), SkillSearch(slow)
    assert a.has_filter and not b.has_filter
    return a, b


def test_filter_table_has_one_row_per_skill(engine, tmp_path):
    a, _ = _two_copies(engine, tmp_path)
    con = sqlite3.connect(a.db_path)
    n_skills = con.execute("SELECT COUNT(*) FROM " + ("skills_base" if a.has_source else "skills")).fetchone()[0]
    assert con.execute("SELECT COUNT(*) FROM skills_filter").fetchone()[0] == n_skills
    con.close()


def test_same_results_with_and_without_the_filter_table(engine, tmp_path):
    fast, slow = _two_copies(engine, tmp_path)
    for q in QUERIES:
        for f in FILTERS:
            ra, rb = fast.search(q, limit=10, **f), slow.search(q, limit=10, **f)
            assert [r["id"] for r in ra["results"]] == [r["id"] for r in rb["results"]], (q, f)
            assert [r["score"] for r in ra["results"]] == [r["score"] for r in rb["results"]], (q, f)
            assert fast.count(q, **f) == slow.count(q, **f), (q, f)
    # the "show every match" path does not use the filter table; it must agree too
    assert [r["id"] for r in fast.search("pdf", limit=None)["results"]] == [r["id"] for r in slow.search("pdf", limit=None)["results"]]


def test_same_facets_with_and_without_the_filter_table(engine, tmp_path):
    fast, slow = _two_copies(engine, tmp_path)
    assert fast.facets() == slow.facets()


def test_rebuilding_the_filter_table_twice_changes_nothing(engine, tmp_path):
    a, _ = _two_copies(engine, tmp_path)
    con = sqlite3.connect(a.db_path)
    assert add_filter_table(con) == add_filter_table(con)
    con.close()
