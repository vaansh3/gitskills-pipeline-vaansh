import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gitskills.dataset.export import local_path, safe_segment


def test_safe_segment():
    assert safe_segment('a:b*c?') == "a_b_c_"
    assert safe_segment("..") == "_"
    assert len(safe_segment("x" * 500)) == 120


def test_local_path_layout_and_traversal():
    seen = set()
    assert local_path("o/r", "skills/pdf/SKILL.md", seen) == "o/r/skills/pdf/SKILL.md"
    assert local_path("o/r", "../../etc/passwd", set()) == "o/r/etc/passwd"


def test_case_insensitive_collisions_get_suffix():
    seen = set()
    a = local_path("o/r", "Skills/x/SKILL.md", seen)
    b = local_path("o/r", "skills/x/SKILL.md", seen)
    c = local_path("o/r", "SKILLS/x/SKILL.md", seen)
    assert len({a.lower(), b.lower(), c.lower()}) == 3
    assert b.endswith("SKILL__2.md") and c.endswith("SKILL__3.md")


def test_export_writes_code_files_next_to_skill(tmp_path):
    import json
    from gitskills.dataset.export import export_all
    clean = {"repo": "o/r", "path": "s/SKILL.md", "name": "n", "description": "d", "stars": 1, "license": "MIT",
             "language": "", "has_scripts": True, "has_references": False, "bulk_repo": False, "body_chars": 3}
    (tmp_path / "c.jsonl").write_text(json.dumps(clean) + "\n")
    (tmp_path / "i.jsonl").write_text(json.dumps({"repo_full_name": "o/r", "path": "s/SKILL.md", "content": "# x"}) + "\n")
    sib = [{"repo": "o/r", "path": "s/SKILL.md", "name": "run.py", "size": 3, "content": "hi"},
           {"repo": "o/r", "path": "s/SKILL.md", "name": "gone.sh", "size": 9, "content": None}]
    (tmp_path / "s.jsonl").write_text("\n".join(json.dumps(x) for x in sib) + "\n")
    out = tmp_path / "out"
    export_all(tmp_path / "c.jsonl", tmp_path / "i.jsonl", out, siblings_path=tmp_path / "s.jsonl")
    assert (out / "o/r/s/run.py").read_text() == "hi"
    assert "gone.sh" in (out / "o/r/s/_NOT_INCLUDED.txt").read_text()
