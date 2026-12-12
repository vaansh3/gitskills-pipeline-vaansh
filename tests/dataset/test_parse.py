import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gitskills.dataset.parse import parse_frontmatter, parse_skill, split_sections


def rec(content, path="skills/demo/SKILL.md", **kw):
    base = {"repo_full_name": "o/r", "path": path, "file_sha": "x", "content": content}
    base.update(kw)
    return base


def test_valid_yaml():
    f, body, status = parse_frontmatter("---\nname: a\ndescription: b\n---\n# T\ntext")
    assert status == "yaml" and f["name"] == "a" and body.startswith("# T")


def test_folded_description_is_read():
    txt = "---\nname: pr\ndescription: >-\n  Creates a PR\n  with steps.\n---\nbody"
    p = parse_skill(rec(txt))
    assert p["name"] == "pr"
    assert p["description"] == "Creates a PR with steps."


def test_broken_yaml_is_recovered():
    txt = '---\nname: x\ndescription: Use when: a: b\nbad: [unclosed\n---\nbody'
    p = parse_skill(rec(txt))
    assert p["frontmatter_status"] == "recovered"
    assert p["name"] == "x"


def test_no_frontmatter_uses_heading_then_folder():
    p = parse_skill(rec("# Obsidian Bridge\n\nReference this skill when working with the API."))
    assert p["frontmatter_status"] == "none"
    assert p["name"] == "Obsidian Bridge" and p["name_source"] == "heading"
    assert p["description_source"] == "body"
    q = parse_skill(rec("just text with no heading at all, nothing else.", path="a/my-skill/SKILL.md"))
    assert q["name"] == "my-skill" and q["name_source"] == "folder"


def test_bom_and_crlf():
    p = parse_skill(rec("﻿---\r\nname: a\r\ndescription: d\r\n---\r\nbody"))
    assert p["frontmatter_status"] == "yaml" and p["name"] == "a"


def test_tags_dict_and_string():
    assert parse_skill(rec("---\nname: a\ntags: x, y\n---\nb"))["tags"] == ["x", "y"]
    assert parse_skill(rec("---\nname: a\ntags:\n  k1: 1\n  k2: 2\n---\nb"))["tags"] == ["k1", "k2"]


def test_sections_ignore_headings_in_code_fences():
    body = "# A\none\n```\n# not a heading\n```\n## B\ntwo"
    s = split_sections(body)
    assert [x["title"] for x in s] == ["A", "B"]


def test_lone_surrogate_is_sanitized():
    p = parse_skill(rec("---\nname: a\ndescription: bad \ud83d char\n---\nbody"))
    p["description"].encode("utf-8")


def test_description_from_the_database_is_not_labelled_as_frontmatter():
    p = parse_skill(rec("# Plain Skill\n\nSome body text that is long enough to count.", db_description="From the database."))
    assert p["description"] == "From the database."
    assert p["description_source"] == "database"
    q = parse_skill(rec("---\nname: a\ndescription: From the header.\n---\nbody", db_description="From the database."))
    assert q["description"] == "From the header." and q["description_source"] == "frontmatter"
    r = parse_skill(rec("---\nname: a\n---\n# T\n\nA real first paragraph of the body text.", db_description=""))
    assert r["description_source"] == "body"
