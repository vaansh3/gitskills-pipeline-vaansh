import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.console import utf8_stdio
from gitskills.search import SkillSearch

utf8_stdio()


def to_text(s: str, color: bool) -> str:
    on, off = ("\033[1;33m", "\033[0m") if color else ("*", "*")
    s = s.replace("<mark>", on).replace("</mark>", off)
    return html.unescape(s)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Search the skill collection.")
    ap.add_argument("query", nargs="+", help="keywords")
    ap.add_argument("--top", type=int, default=10, help="how many results (default 10)")
    ap.add_argument("--all", action="store_true", help="show every match (ignores --top and the 3-per-repo limit)")
    ap.add_argument("--in", dest="fields", metavar="FIELDS", default="name,description,body",
                    help="where to look: any of name, description, body, comma separated (default: all three)")
    ap.add_argument("--include-duplicates", action="store_true",
                    help="also show near-duplicate copies (hidden by default)")
    ap.add_argument("--status", action="append",
                    choices=["kept", "exact_copy", "near_duplicate", "stub", "test_or_vendor", "malware"],
                    help="which group to search (repeat for several). Default: kept, the main library")
    ap.add_argument("--min-stars", type=int, default=0)
    ap.add_argument("--license", action="append", help='e.g. MIT, Apache-2.0, None (repeat to allow several)')
    ap.add_argument("--language", action="append", help="repository language, e.g. Python (repeat to allow several)")
    ap.add_argument("--scripts", action="store_true", help="only skills that ship scripts or references")
    ap.add_argument("--code", action="store_true", help="only skills that include code files")
    ap.add_argument("--hide-bulk", action="store_true", help="hide bulk-generated repositories")
    ap.add_argument("--show", type=int, metavar="N", help="print the full SKILL.md of result N")
    ap.add_argument("--save", metavar="DIR", help="write each result as a folder (SKILL.md + its code files) into DIR")
    ap.add_argument("--zip", metavar="FILE", help="write the results into a zip file")
    ap.add_argument("--db", default=str(ROOT / "data/processed/skills.db"))
    a = ap.parse_args(argv)

    try:
        engine = SkillSearch(a.db)
    except FileNotFoundError as e:
        sys.exit(str(e))
    q = " ".join(a.query)
    res = engine.search(q, limit=None if a.all else a.top, min_stars=a.min_stars, license=a.license,
                        language=a.language, has_scripts=a.scripts, has_code=a.code, hide_bulk=a.hide_bulk,
                        fields=a.fields, include_duplicates=a.include_duplicates, status=a.status)
    items = res["results"]
    color = sys.stdout.isatty()
    bold, dim, off = ("\033[1m", "\033[2m", "\033[0m") if color else ("", "", "")

    if a.show:
        if not 1 <= a.show <= len(items):
            sys.exit(f"No result number {a.show} (got {len(items)} results).")
        print(engine.get(items[a.show - 1]["id"])["content"])
        return 0

    if not items:
        print(f'No skills found for "{q}". Try fewer or different words.')
        return 0

    print(f'\n{len(items)} skills for "{q}"\n')
    for i, r in enumerate(items, 1):
        badges = [b for b, on in (("scripts", r["has_scripts"] or r["has_references"]),
                                  ("bulk repo", r["bulk_repo"]),
                                  ("partial match", r["match"] == "some"),
                                  (r["status_label"].lower() + (" of " + r["duplicate_of"] if r["duplicate_of"] else ""), r["status"] != "kept")) if on]
        print(f"{bold}{i:>2}. {r['name']}{off}   {dim}{r['score']}% match in {r['match_in']}  "
              f"{r['stars']:,} stars  {r['license']}  {r['language'] or '-'}"
              f"{'  [' + ', '.join(badges) + ']' if badges else ''}{off}")
        desc = to_text(r["description"] or r["snippet"], color)
        print("    " + (desc[:230] + ("..." if len(desc) > 230 else "")))
        print(f"    {dim}{r['url']}{off}\n")

    if a.save:
        out = Path(a.save)
        import io, zipfile
        out.mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(engine.make_zip([r["id"] for r in items]))).extractall(out)
        print(f"Saved {len(items)} skill folders (SKILL.md + code files) to {out}")
    if a.zip:
        Path(a.zip).write_bytes(engine.make_zip([r["id"] for r in items]))
        print(f"Wrote {a.zip}")
    if not (a.save or a.zip):
        print(f"{dim}Tip: add --show 1 to read a skill, --save DIR or --zip FILE to keep them.{off}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
