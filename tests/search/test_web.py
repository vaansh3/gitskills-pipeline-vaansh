import json
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "search_app/web_app"))

from gitskills.search.index import build_index
from gitskills.search import SkillSearch
import server


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_markdown_renderer_is_safe_and_correct():
    r = subprocess.run(["node", str(ROOT / "tests/search/md_test.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("web")
    rows = [{
        "repo": "a/b", "path": "pdf/SKILL.md", "name": "pdf-tool", "description": "Work with PDF files.",
        "tags": [], "category": "", "sections": [], "body": "Extract text from a PDF.", "body_chars": 25,
        "stars": 5, "forks": 0, "license": "MIT", "language": "Python", "has_scripts": False,
        "has_references": False, "bulk_repo": False, "duplicate_count": 0, "also_in": [],
        "pushed_at": None, "frontmatter_status": "yaml"}]
    (d / "c.jsonl").write_text(json.dumps(rows[0]))
    (d / "i.jsonl").write_text(json.dumps({"repo_full_name": "a/b", "path": "pdf/SKILL.md", "content": "# ORIGINAL pdf"}))
    build_index(d / "c.jsonl", d / "i.jsonl", d / "t.db")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(SkillSearch(d / "t.db")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, dict(r.headers), r.read()


def test_pages_and_static(base):
    st, h, body = get(base + "/")
    assert st == 200 and b"GitSkills" in body and "frame-ancestors" in h["Content-Security-Policy"]
    assert get(base + "/static/app.js")[0] == 200


def test_search_skill_download_zip(base):
    data = json.loads(get(base + "/api/search?q=pdf")[2])
    assert data["count"] == 1 and data["results"][0]["name"] == "pdf-tool"
    sid = data["results"][0]["id"]
    assert json.loads(get(f"{base}/api/skill/{sid}")[2])["content"] == "# ORIGINAL pdf"
    st, h, body = get(f"{base}/download/{sid}")
    assert body == b"# ORIGINAL pdf" and "attachment" in h["Content-Disposition"]
    assert get(base + "/zip?q=pdf&n=5")[2][:2] == b"PK"
    assert json.loads(get(base + "/api/facets")[2])["total"] == 1


def test_repeated_licence_and_language_parameters(base):
    both = json.loads(get(base + "/api/search?q=pdf&license=Apache-2.0&license=MIT&language=Python&language=Rust")[2])
    assert both["count"] == 1
    other = json.loads(get(base + "/api/search?q=pdf&license=Apache-2.0&license=GPL-3.0")[2])
    assert other["count"] == 0
    assert json.loads(get(base + "/api/count?q=pdf&license=MIT&license=Apache-2.0")[2])["total"] == 1


@pytest.mark.parametrize("path", ["/static/../server.py", "/static/%2e%2e/server.py", "/static/nope.js",
                                  "/api/skill/999", "/api/skill/abc", "/download/999", "/nothing"])
def test_bad_paths_are_404_not_files(base, path):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(base + path)
    assert e.value.code == 404


def test_odd_parameters_do_not_crash(base):
    for q in ["/api/search?q=%22&limit=abc", "/api/search?q=a&min_stars=-5&limit=9999", "/api/search"]:
        assert get(base + q)[0] == 200


def test_limit_max_and_scope_and_duplicates_params(base):
    ok = lambda qs: json.loads(get(base + "/api/search?" + qs)[2])["count"]
    assert ok("q=pdf&limit=max") == 1
    assert ok("q=pdf&in=name") == 1
    assert ok("q=extract&in=name") == 0
    assert ok("q=extract&in=body") == 1
    assert ok("q=extract&in=bogus") == 1
    assert ok("q=pdf&dups=1") == 1
    assert json.loads(get(base + "/api/facets")[2])["duplicates"] == 0


@pytest.fixture(scope="module")
def base_many(tmp_path_factory):
    d = tmp_path_factory.mktemp("webmany")
    rows = [{
        "repo": f"o{i}/r", "path": "s/SKILL.md", "name": f"zipper-{i}", "description": "A zipper skill.",
        "tags": [], "category": "", "sections": [], "body": "Zip things up " * 20, "body_chars": 280,
        "stars": i, "forks": 0, "license": "MIT", "language": "Python", "has_scripts": False,
        "has_references": False, "bulk_repo": False, "duplicate_count": 0, "also_in": [],
        "pushed_at": None, "frontmatter_status": "yaml"} for i in range(60)]
    (d / "c.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    (d / "i.jsonl").write_text("\n".join(json.dumps({"repo_full_name": r["repo"], "path": r["path"],
                                                      "content": "# " + r["name"]}) for r in rows))
    build_index(d / "c.jsonl", d / "i.jsonl", d / "t.db")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(SkillSearch(d / "t.db")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def zip_skill_count(url):
    import io
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(get(url)[2])).namelist()
    return len({n.split("/")[0] for n in names})


def test_zip_matches_the_list_on_the_page_even_above_50(base_many):
    assert zip_skill_count(base_many + "/zip?q=zipper&limit=max") == 60
    assert zip_skill_count(base_many + "/zip?q=zipper&n=500") == 60
    assert zip_skill_count(base_many + "/zip?q=zipper&limit=25") == 25
    assert zip_skill_count(base_many + "/zip?q=zipper&limit=max&in=name") == 60


def test_zip_of_only_the_ticked_skills(base_many):
    ids = [r["id"] for r in json.loads(get(base_many + "/api/search?q=zipper&limit=15")[2])["results"]]
    pick = [ids[4], ids[0], ids[2]]
    data = get(f"{base_many}/zip?ids={pick[0]},{pick[1]},{pick[1]},{pick[2]},abc,99999999")[2]
    import io
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    firsts = sorted({n.split("/")[0] for n in names})
    assert len(firsts) == 3 and [f.split("-", 1)[0] for f in firsts] == ["01", "02", "03"]


def test_zip_with_nothing_ticked_is_refused(base_many):
    import urllib.error
    with pytest.raises(urllib.error.HTTPError) as e:
        get(base_many + "/zip?ids=")
    assert e.value.code == 400


def test_count_and_field_counts_endpoints(base_many):
    assert json.loads(get(base_many + "/api/count?q=zipper")[2]) == {"total": 60}
    fc = json.loads(get(base_many + "/api/fieldcounts?q=zipper")[2])
    assert fc["name"] == 60 and fc["description"] == 60 and fc["body"] == 0



def test_status_param_and_facets(base):
    ok = lambda qs: json.loads(get(base + "/api/search?" + qs)[2])["count"]
    assert ok("q=pdf") == ok("q=pdf&status=kept") == ok("q=pdf&status=bogus") == 1
    assert ok("q=pdf&status=stub") == 0
    f = json.loads(get(base + "/api/facets")[2])
    assert [s["value"] for s in f["statuses"]] == ["kept"] and f["all_total"] == f["total"]
