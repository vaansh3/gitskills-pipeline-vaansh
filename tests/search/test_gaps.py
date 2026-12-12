"""Empty text: every row of the release is in the search database, so its total equals the release total."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gitskills.search import SkillSearch
from gitskills.search.gaps import add_gaps
from gitskills.search.index import build_index
from test_search import rec


def _release(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE repos(full_name TEXT, stars INTEGER, forks INTEGER, language TEXT, license TEXT, pushed_at TEXT);
    CREATE TABLE artifacts(repo_full_name TEXT, path TEXT, filename TEXT, file_sha TEXT, name TEXT, description TEXT,
                           dedup_primary INTEGER, has_scripts INTEGER, has_references INTEGER);
    INSERT INTO repos VALUES ('a/one', 5, 1, 'Python', 'MIT', NULL), ('b/two', 2, 0, 'Go', 'MIT', NULL);
    INSERT INTO artifacts VALUES
      ('a/one', 'pdf/SKILL.md', 'SKILL.md', 'sha1', 'pdf', 'pdf tool', 1, 0, 0),
      ('b/two', 'pdf/SKILL.md', 'SKILL.md', 'sha1', NULL, NULL, 0, 0, 0),
      ('a/one', 'nofetch/SKILL.md', 'SKILL.md', 'sha2', 'nofetch', 'never fetched', 1, 0, 0),
      ('b/two', 'orphan/SKILL.md', 'SKILL.md', 'sha2', NULL, NULL, 0, 0, 0),
      ('b/two', 'unnamed/SKILL.md', 'SKILL.md', 'sha3', NULL, NULL, 1, 0, 0);
    """)
    c.commit(); c.close()


def test_every_release_row_ends_up_in_the_database(tmp_path):
    kept = dict(rec("a/one", "pdf/SKILL.md", "pdf", "pdf tool", "Use pdfplumber on a PDF."), file_sha="sha1")
    (tmp_path / "c.jsonl").write_text(json.dumps(kept))
    (tmp_path / "i.jsonl").write_text(json.dumps({"repo_full_name": "a/one", "path": "pdf/SKILL.md", "content": "# pdf"}))
    (tmp_path / "copies.jsonl").write_text(json.dumps({"repo": "b/two", "path": "pdf/SKILL.md", "file_sha": "sha1", "stars": 2}))
    build_index(tmp_path / "c.jsonl", tmp_path / "i.jsonl", tmp_path / "t.db", copies_path=tmp_path / "copies.jsonl")
    _release(tmp_path / "release.db")
    assert SkillSearch(tmp_path / "t.db").facets()["all_total"] == 2          # kept + its exact copy

    res = add_gaps(tmp_path / "t.db", tmp_path / "release.db")
    assert res == {"source_total": 5, "database_total": 5, "added": 3, "match": True}
    eng = SkillSearch(tmp_path / "t.db")
    f = eng.facets()
    assert f["all_total"] == 5
    assert {s["value"]: s["n"] for s in f["statuses"]}["empty_text"] == 3

    found = eng.search("nofetch", status=["empty_text"])["results"]
    assert [(r["name"], r["status"]) for r in found] == [("nofetch", "empty_text")]
    assert eng.search("nofetch")["results"] == []                              # hidden unless ticked
    assert any(r["name"] == "unnamed" for r in eng.search("unnamed", status=["empty_text"])["results"])  # folder name
    assert eng.get(found[0]["id"])["content"] == ""

    again = add_gaps(tmp_path / "t.db", tmp_path / "release.db")               # safe to run twice
    assert again["added"] == 0 and again["match"] and SkillSearch(tmp_path / "t.db").facets()["all_total"] == 5
