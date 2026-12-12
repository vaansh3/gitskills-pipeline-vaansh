import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gitskills.dataset.clean import (
    clean, duplicate_groups, junk_path_reason, normalize_text,
)


def words(prefix, n=500):
    return " ".join(f"{prefix}{i}" for i in range(n))


def skill(repo="o/r", path="skills/a/SKILL.md", body=None, stars=0, name="a", **kw):
    body = body if body is not None else words("alpha")
    p = {
        "repo": repo, "path": path, "name": name, "description": "d",
        "description_source": "frontmatter", "frontmatter_status": "yaml",
        "body": body, "body_chars": len(body), "sections": [], "stars": stars,
    }
    p.update(kw)
    return p


def test_normalize_text():
    assert normalize_text("a  \n\n\n\nb​ \n") == "a\n\nb"


def test_junk_paths():
    assert junk_path_reason("repo/tests/fixtures/x/SKILL.md") == ("test_or_vendor_path", "tests")
    assert junk_path_reason("a/node_modules/pkg/skill/SKILL.md") == ("test_or_vendor_path", "node_modules")
    assert junk_path_reason("Dataset/Skills/malware/Foo/SKILL.md") == ("malicious_sample", "malware")
    assert junk_path_reason("skills/testing-guide/SKILL.md") is None
    assert junk_path_reason("SKILL.md") is None


def test_skill_named_test_is_kept_and_vendor_is_kept():
    assert junk_path_reason(".claude/skills/test/SKILL.md") is None
    assert junk_path_reason("repo/vendor/other/skills/x/SKILL.md") is None


def test_cjk_short_body_is_not_a_stub():
    body = ("高级类型 条件类型 映射类型 模板字面量类型 递归类型 " * 4).strip()
    assert 80 <= len(body) < 200
    kept, _, _, _ = clean([skill(body=body, name="ts")])
    assert len(kept) == 1
    latin = "x" * len(body)
    kept2, removed2, _, _ = clean([skill(body=latin, name="lat")])
    assert not kept2 and removed2[0]["reason"] == "stub"


def test_exact_and_near_duplicates_grouped():
    a = words("alpha")
    near = a.replace("alpha10", "changed1").replace("alpha250", "changed2")
    other = words("beta")
    groups = duplicate_groups([a, a, near, other])
    assert len(groups) == 1 and sorted(groups[0]) == [0, 1, 2]


def test_different_skills_not_merged():
    assert duplicate_groups([words("alpha"), words("beta")]) == []


def test_clean_drops_stub_and_junk_and_keeps_best_duplicate():
    recs = [
        skill(path="a/SKILL.md", body="tiny"),
        skill(path="tests/fixtures/x/SKILL.md"),
        skill(repo="big/orig", path="s/SKILL.md", stars=500, name="orig"),
        skill(repo="small/copy", path="s/SKILL.md", stars=1, name="copy"),
        skill(repo="x/y", path="z/SKILL.md", body=words("gamma"), name="uniq"),
    ]
    kept, removed, summary, duplicates = clean(recs)
    assert {p["name"] for p in kept} == {"orig", "uniq"}
    assert [d["name"] for d in duplicates] == ["copy"]
    assert duplicates[0]["is_duplicate"] and duplicates[0]["duplicate_of"] == "big/orig/s/SKILL.md"
    assert duplicates[0]["body"] and summary["duplicates_kept_for_search"] == 1
    assert summary["removed_by_reason"] == {"stub": 1, "test_or_vendor_path": 1, "duplicate": 1}
    orig = next(p for p in kept if p["name"] == "orig")
    assert orig["duplicate_count"] == 1 and orig["also_in"] == ["small/copy"]
    dup = next(r for r in removed if r["reason"] == "duplicate")
    assert dup["duplicate_of"] == "big/orig/s/SKILL.md"


def test_bulk_repo_flag():
    recs = [skill(repo="bulk/r", path=f"s{i}/SKILL.md", body=words(f"u{i}x"), name=f"n{i}") for i in range(50)]
    recs.append(skill(repo="solo/r", path="s/SKILL.md", body=words("solo"), name="solo"))
    kept, _, summary, _ = clean(recs)
    assert summary["bulk_repos"] == 1
    assert all(p["bulk_repo"] for p in kept if p["repo"] == "bulk/r")
    assert not next(p for p in kept if p["repo"] == "solo/r")["bulk_repo"]
