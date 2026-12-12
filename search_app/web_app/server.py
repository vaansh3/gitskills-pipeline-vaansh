import argparse
import json
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

APP = Path(__file__).resolve().parent
ROOT = APP.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gitskills.search import SkillSearch

STATIC = APP / "static"
TYPES = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".svg": "image/svg+xml", ".ico": "image/x-icon"}
CSP = ("default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'self'")


def to_int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def disposition(name, suffix):
    """Download header that is safe for any name. Headers can only carry plain Latin letters, so a Chinese
    name goes in the standard UTF-8 form (filename*) and an ASCII fallback is added for old browsers."""
    full = (re.sub(r"[^\w.-]+", "_", name or "")[:60].strip("._") or "skill") + suffix
    plain = (re.sub(r"[^\w.-]+", "_", name or "", flags=re.ASCII)[:60].strip("._") or "skill") + suffix
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(full, safe='')}"}


def make_handler(engine):
    class Handler(BaseHTTPRequestHandler):
        server_version = "GitSkills/1.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, code, body: bytes, ctype, extra=None):
            headers = [("Content-Type", ctype), ("Content-Length", str(len(body))),
                       ("X-Content-Type-Options", "nosniff"), ("Content-Security-Policy", CSP),
                       ("Cache-Control", "no-store")] + list((extra or {}).items())
            for _, v in headers:
                v.encode("latin-1")  # fails here, before anything is sent, never half-way through a reply
            self.send_response(code)
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _filters(self, qs):
            g = lambda k, d="": qs.get(k, [d])[0]
            return dict(
                min_stars=to_int(g("min_stars"), 0, 0, 10**7),
                license=[v for v in qs.get("license", []) if v][:200] or None,
                language=[v for v in qs.get("language", []) if v][:200] or None,
                has_scripts=g("scripts") in ("1", "true"),
                has_code=g("code") in ("1", "true"),
                hide_bulk=g("hide_bulk") in ("1", "true"),
                fields=g("in") or None, include_duplicates=g("dups") in ("1", "true"),
                status=[v for v in qs.get("status", []) if v][:10] or None,
                risk=g("risk") if g("risk") in ("only", "hide", "only:c1", "only:c2", "only:c3", "only:c4", "only:c5", "only:c6") else None)

        def _search(self, qs, limit_name="limit", default=15, cap=50):
            g = lambda k, d="": qs.get(k, [d])[0]
            raw = g(limit_name).lower()
            limit = None if raw in ("max", "all") else to_int(raw, default, 1, cap)
            return engine.search(g("q")[:200], limit=limit, **self._filters(qs))

        def do_GET(self):
            u = urlparse(self.path)
            qs, path = parse_qs(u.query), u.path
            try:
                if path in ("/", "/index.html"):
                    return self._send(200, (APP / "index.html").read_bytes(), "text/html; charset=utf-8")
                if path.startswith("/static/"):
                    f = (STATIC / path[len("/static/"):]).resolve()
                    if f.parent != STATIC.resolve() or not f.is_file() or f.suffix not in TYPES:
                        return self._json({"error": "not found"}, 404)
                    return self._send(200, f.read_bytes(), TYPES[f.suffix])
                if path == "/api/facets":
                    return self._json(engine.facets())
                if path == "/api/search":
                    return self._json(self._search(qs))
                if path == "/api/count":
                    return self._json({"total": engine.count(qs.get("q", [""])[0][:200], **self._filters(qs))})
                if path == "/api/fieldcounts":
                    return self._json(engine.field_counts(qs.get("q", [""])[0][:200], **self._filters(qs)))
                m = re.fullmatch(r"/api/skill/(\d+)", path)
                if m:
                    s = engine.get(int(m.group(1)))
                    return self._json(s) if s else self._json({"error": "not found"}, 404)
                m = re.fullmatch(r"/download/(\d+)", path)
                if m:
                    s = engine.get(int(m.group(1)))
                    if not s:
                        return self._json({"error": "not found"}, 404)
                    return self._send(200, (s["content"] or "").encode("utf-8"),
                                      "text/markdown; charset=utf-8",
                                      disposition(s["name"], "_SKILL.md"))
                m = re.fullmatch(r"/api/files/(\d+)", path)
                if m:
                    sid = int(m.group(1))
                    s = engine.get(sid)
                    if not s:
                        return self._json({"error": "not found"}, 404)
                    return self._json({"files": engine.list_files(sid), "folder_url": engine.folder_url(s)})
                m = re.fullmatch(r"/api/file/(\d+)", path)
                if m:
                    f = engine.get_file(int(m.group(1)), qs.get("name", [""])[0])
                    return self._json(f) if f else self._json({"error": "not found"}, 404)
                m = re.fullmatch(r"/download-folder/(\d+)", path)
                if m:
                    s = engine.get(int(m.group(1)))
                    if not s:
                        return self._json({"error": "not found"}, 404)
                    return self._send(200, engine.folder_zip(s["id"]), "application/zip",
                                      disposition(s["name"], "_folder.zip"))
                if path == "/zip" and re.search(r"(^|&)ids=", u.query):
                    ids = list(dict.fromkeys(int(x) for x in re.findall(r"\d+", qs.get("ids", [""])[0])))[:2000]
                    if not ids:
                        return self._json({"error": "no skills selected"}, 400)
                    return self._send(200, engine.make_zip(ids), "application/zip",
                                      {"Content-Disposition": 'attachment; filename="skills_selected.zip"'})
                if path == "/zip":
                    res = self._search(qs, "limit" if "limit" in qs else "n", 10, 10**6)
                    data = engine.make_zip([r["id"] for r in res["results"]])
                    return self._send(200, data, "application/zip",
                                      disposition("skills_" + qs.get("q", ["skills"])[0][:40], ".zip"))
                return self._json({"error": "not found"}, 404)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                print("error:", repr(e), file=sys.stderr)
                try:
                    self._json({"error": "internal error"}, 500)
                except OSError:
                    pass

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Run the skill search web app.")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to listen on; use 0.0.0.0 on a cluster node so an SSH tunnel from the login node can reach it")
    ap.add_argument("--db", default=str(ROOT / "data/processed/skills.db"))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    try:
        engine = SkillSearch(a.db)
    except FileNotFoundError as e:
        sys.exit(str(e))
    if not engine.has_risk:
        print("Note: this database has no stored safety scan. Run:  python search_app/1_build_index.py  "
              "(or python search_app/4_scan_risk.py) to enable the unsafe-skills filter and faster searches.")
    print("Loading the index...", flush=True)
    engine.warm()
    try:
        srv = ThreadingHTTPServer((a.host, a.port), make_handler(engine))
    except OSError:
        sys.exit(f"Port {a.port} is busy. Try:  python search_app/web_app/server.py --port {a.port + 1}")
    url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}"
    print(f"GitSkills Search is running at {url}   (press Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
