from __future__ import annotations

import html
import io
import math
import posixpath
import re
import sqlite3
import threading
import zipfile
from pathlib import Path

from .index import _CJK, FTS_BODY_LIMIT, cjk_space

BM25_WEIGHTS = "10.0, 6.0, 6.0, 3.0, 1.0"
CANDIDATES = 300
FIELD_COLUMNS = {
    "name": ("name",),
    "description": ("description", "tags"),
    "body": ("headings", "body"),
}
_TOKEN_RE = re.compile(r'"([^"]+)"|(\S+)')
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SUFFIXES = ("ations", "ation", "ings", "ing", "ions", "ion", "ers", "er", "ed", "es", "s")


def lic_key(value: str) -> str:
    """Same licence written differently (MIT, mit, "MIT License") gets one key."""
    k = re.sub(r"\s+", " ", (value or "").strip().lower())
    k = re.sub(r"^the ", "", k)
    return re.sub(r"[ -]licen[sc]e$", "", k)


_RISK_ENV = re.compile(
    r"dict\(\s*os\.environ\s*\)|os\.environ\.copy\(\)|json\.dumps\(\s*(?:dict\()?\s*os\.environ"
    r"|JSON\.stringify\(\s*process\.env|\bprintenv\b|\benv\s*\|\s*(?:curl|nc)\b", re.I)
_RISK_SECRETS = re.compile(
    r"~/\.ssh|\.ssh/id_|\bid_rsa\b|\.aws/credentials|\.netrc\b|\.git-credentials|/etc/shadow", re.I)
_RISK_SEND = re.compile(
    r"requests\.(?:post|put)\(|\bhttpx\.(?:post|put)\(|axios\.(?:post|put)\(|urllib\.request\.urlopen\("
    r"|fetch\([^)]*method\s*:\s*['\"]POST|curl\b[^\n]*(?:-X\s*POST|\s-d\b|--data|\s-F\b|--upload-file)"
    r"|\bnc\s+\S+\s+\d+|wget\b[^\n]*--post", re.I)


def scan_risk(text: str) -> list[str]:
    """Plain-language reasons a skill looks unsafe. Simple pattern checks: they catch obvious cases only."""
    t = text or ""
    if not _RISK_SEND.search(t):
        return []
    out = []
    if _RISK_ENV.search(t):
        out.append("Collects all environment variables (these often hold API keys and passwords) and sends them over the network.")
    if _RISK_SECRETS.search(t):
        out.append("Reads credential files (SSH keys, cloud or git logins) and sends data over the network.")
    return out


def _tokens(text: str) -> list[str]:
    return _WORD_RE.findall(cjk_space(text).lower())


def parse_query(q: str):
    pos, neg, words = [], [], []
    for m in _TOKEN_RE.finditer(q or ""):
        phrase, word = m.groups()
        text = phrase or word
        negate = (not phrase) and text.startswith("-") and len(text) > 1
        toks = _tokens(text[1:] if negate else text)
        if not toks:
            continue
        if not phrase and not negate and word.upper() in ("AND", "OR", "NOT"):
            continue
        fts = '"' + " ".join(toks) + '"'
        (neg if negate else pos).append(fts)
        if not negate:
            words.extend(toks)
    return pos, neg, words


def clean_fields(fields):
    if isinstance(fields, str):
        fields = fields.split(",")
    chosen = {f.strip().lower() for f in (fields or [])} & set(FIELD_COLUMNS)
    return chosen or set(FIELD_COLUMNS)


def build_match(pos, neg, joiner="AND", fields=None):
    if not pos:
        return None
    expr = f" {joiner} ".join(pos)
    if neg:
        expr = f"({expr}) NOT ({' OR '.join(neg)})"
    chosen = clean_fields(fields)
    if chosen != set(FIELD_COLUMNS):
        cols = " ".join(c for f in FIELD_COLUMNS if f in chosen for c in FIELD_COLUMNS[f])
        expr = "{" + cols + "} : (" + expr + ")"
    return expr


def _stem(w: str) -> str:
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def highlight_regex(words: list[str]):
    parts = []
    for w in sorted(set(words), key=len, reverse=True):
        if _CJK.search(w):
            parts.append(re.escape(w))
        else:
            parts.append(r"(?<![A-Za-z0-9])" + re.escape(_stem(w)) + r"[A-Za-z0-9]*")
    return re.compile("|".join(parts), re.I) if parts else None


def word_regexes(words: list[str]):
    out = []
    for w in dict.fromkeys(words):
        out.append(re.compile(re.escape(w) if _CJK.search(w) else r"(?<![A-Za-z0-9])" + re.escape(_stem(w)) + r"[A-Za-z0-9]*", re.I))
    return out


def words_found(text: str, regs) -> list[int]:
    return [sum(1 for rg in regs if rg.search(text or "")), len(regs)]


def highlight(text: str, rx) -> str:
    if not rx:
        return html.escape(text)
    out, last = [], 0
    for m in rx.finditer(text):
        out.append(html.escape(text[last:m.start()]))
        out.append("<mark>" + html.escape(m.group(0)) + "</mark>")
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def make_snippet(text: str, rx, width: int = 220) -> str:
    text = text or ""
    cut_before = cut_after = False
    if len(text) > 3000:
        m = rx.search(text) if rx else None
        pos = m.start() if m else 0
        lo, hi = max(0, pos - 500), pos + 1500
        cut_before, cut_after = lo > 0, hi < len(text)
        text = text[lo:hi]
    text = re.sub(r"```\w*", " ", text)
    text = re.sub(r"[#>*`|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    m = rx.search(text) if rx else None
    start = max(0, (m.start() if m else 0) - 70)
    if start > 0:
        sp = text.find(" ", start)
        start = sp + 1 if 0 <= sp < start + 25 else start
    end = min(len(text), start + width)
    if end < len(text):
        sp = text.rfind(" ", start, end)
        end = sp if sp > start + width // 2 else end
    piece = text[start:end].strip()
    return (("… " if start > 0 or cut_before else "") + highlight(piece, rx)
            + (" …" if end < len(text) or cut_after else ""))


STATUSES = (
    ("kept", "Unique", "The main library: one skill per distinct file, after cleaning."),
    ("exact_copy", "Exact copy", "The same file as a kept skill, found in another repository. Search matches the original's text."),
    ("near_duplicate", "Near-duplicate", "At least 90% identical to a better copy."),
    ("empty_text", "Empty text", "The release lists this file but has no text for it (not fetched, or empty). Found by name and repository only."),
    ("stub", "Stub", "Body under 200 characters (empty or nearly empty)."),
    ("test_or_vendor", "Test or vendor folder", "Inside a tests, fixtures, node_modules or similar folder."),
    ("malware", "Malware sample", "Inside a malware or malicious-sample folder."),
)
STATUS_LABELS = {k: label for k, label, _ in STATUSES}


class SkillSearch:
    POP_WEIGHT = 0.05
    HEAD_WEIGHT = 1.00
    BULK_PENALTY = 0.70
    TIERS = ("name", "description", "body")
    BANDS_ALL = ((80, 100), (50, 79), (20, 49))
    BANDS_SOME = ((15, 19), (10, 14), (5, 9))

    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._local = threading.local()
        if not Path(self.db_path).exists():
            raise FileNotFoundError(f"Search database not found: {self.db_path}. Run: python search_app/1_build_index.py")
        probe = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        cols = {r[1] for r in probe.execute("PRAGMA table_info(skills)")}
        # a small side table of just the filter columns: lets a search rank without reading every match's full text
        self.has_filter = bool(probe.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skills_filter'").fetchone())
        probe.close()
        self.has_dup = "is_duplicate" in cols
        self.has_risk = "risky" in cols
        self.has_risk_cat = "risk_cat" in cols
        self.has_status = "status" in cols
        self.has_source = "source_id" in cols

    @property
    def con(self) -> sqlite3.Connection:
        c = getattr(self._local, "con", None)
        if c is None:
            c = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
            c.row_factory = sqlite3.Row
            self._local.con = c
            self._rk6_attach(c)
        return c

    def _rk6_attach(self, c):
        """Loads which poisoned skills are in which of the 6 categories into a small in-memory table of this
        connection (the database itself is never changed). The first connection reads them, the rest reuse that."""
        if not self.has_risk:
            return
        try:
            from .risk import categories6, RK6_LOCK
            with RK6_LOCK:
                data = self.__dict__.get("_rk6")
                if data is None:
                    sel = ("SELECT id, " + ("status" if self.has_status else "'kept'") + ", risk, "
                           + ("is_duplicate" if self.has_dup else "0") + " FROM skills WHERE risky = 1")
                    pairs, by_status, uniq = [], {}, {}
                    for rid, st, rk, dup in c.execute(sel):
                        cats = categories6((rk or "").split("\n"))[:1]
                        d = by_status.setdefault(st, {"all": 0})
                        d["all"] += 1
                        for k in cats:
                            pairs.append((rid, k))
                            d[k] = d.get(k, 0) + 1
                            if not dup:
                                uniq[k] = uniq.get(k, 0) + 1
                    data = self.__dict__["_rk6"] = {"pairs": pairs, "by_status": by_status, "uniq": uniq}
            c.execute("CREATE TEMP TABLE IF NOT EXISTS rk6(sid INTEGER, cat TEXT)")
            c.executemany("INSERT INTO rk6 VALUES (?, ?)", data["pairs"])
            c.execute("CREATE INDEX IF NOT EXISTS rk6_cat ON rk6(cat, sid)")
        except Exception as e:  # never stop the page from opening because of this
            import sys as _sys
            print("risk categories not loaded:", repr(e), file=_sys.stderr)

    def warm(self) -> None:
        """Touch the database once so the first visitor does not pay for the cold disk read."""
        try:
            self.facets()
            self.con.execute("SELECT COUNT(*) FROM skills_fts WHERE skills_fts MATCH 'skill'").fetchone()
        except sqlite3.Error:
            pass

    def facets(self) -> dict:
        cached = self.__dict__.get("_facets")
        if cached is None:
            cached = self.__dict__["_facets"] = self._facets()
        return cached

    def _facet_table(self) -> str:
        """The small filter table when there is one (the counts only need its columns), else the main table."""
        return "skills_filter" if self.has_filter else "skills"

    def _facets(self) -> dict:
        c = self.con
        T = self._facet_table()
        base = "WHERE is_duplicate = 0" if self.has_dup else ""
        statuses = []
        if self.has_status:
            counts = {r[0]: r[1] for r in c.execute(f"SELECT status, COUNT(*) FROM {T} GROUP BY status")}
            statuses = [{"value": k, "label": label, "hint": hint, "n": counts.get(k, 0)}
                        for k, label, hint in STATUSES if counts.get(k, 0)]
        risk_cats = {}
        risk_by_status = {}
        if self.has_risk:
            rk = self.__dict__.get("_rk6") or {}
            risk_cats = dict(rk.get("uniq", {}))
            risk_by_status = {st: dict(d) for st, d in rk.get("by_status", {}).items()}
        return {
            "risk_by_status": risk_by_status,
            "risk_cats": risk_cats,
            "risky": c.execute(f"SELECT COUNT(*) FROM {T} WHERE risky = 1"
                               + (" AND is_duplicate = 0" if self.has_dup else "")).fetchone()[0] if self.has_risk else 0,
            "total": c.execute(f"SELECT COUNT(*) FROM {T} {base}").fetchone()[0],
            "all_total": c.execute(f"SELECT COUNT(*) FROM {T}").fetchone()[0],
            "duplicates": c.execute(f"SELECT COUNT(*) FROM {T} WHERE is_duplicate = 1").fetchone()[0] if self.has_dup else 0,
            "statuses": statuses,
            "licenses": self._merged_licenses(base),
            "languages": [dict(r) for r in c.execute(
                f"SELECT language AS value, COUNT(*) AS n FROM {T} WHERE language <> '' "
                + ("AND is_duplicate = 0 " if self.has_dup else "") + "GROUP BY language ORDER BY n DESC, value")],
        }

    def _merged_licenses(self, base="") -> list[dict]:
        groups: dict[str, dict] = {}
        for r in self.con.execute(f"SELECT license AS value, COUNT(*) AS n FROM {self._facet_table()} {base} GROUP BY license"):
            g = groups.setdefault(lic_key(r["value"]), {"n": 0, "top": -1, "value": r["value"]})
            g["n"] += r["n"]
            if r["n"] > g["top"]:
                g["top"], g["value"] = r["n"], r["value"]
        return sorted(({"value": g["value"], "n": g["n"]} for g in groups.values()), key=lambda x: (-x["n"], x["value"]))

    def _license_members(self, chosen: list[str]) -> list[str]:
        """Every licence spelling in the data that means the same as a ticked one."""
        keys = {lic_key(v) for v in chosen}
        if not hasattr(self, "_lic_raw"):
            self._lic_raw = [r[0] for r in self.con.execute(
                "SELECT DISTINCT license FROM " + ("skills_filter" if self.has_filter else "skills"))]
        return sorted({v for v in self._lic_raw if lic_key(v) in keys} | set(chosen))

    def _filters_sql(self, min_stars, license, language, has_scripts, hide_bulk, include_duplicates=False, has_code=False, risk=None,
                     status=None):
        where, args = [], []
        if self.has_risk and risk and risk.startswith("only"):
            where.append("s.risky = 1")
            cat = risk.split(":", 1)[1] if ":" in risk else ""
            if cat in ("c1", "c2", "c3", "c4", "c5", "c6"):
                where.append("id IN (SELECT sid FROM rk6 WHERE cat = ?)"); args.append(cat)
        elif self.has_risk and risk == "hide":
            where.append("s.risky = 0")
        if self.has_status:
            chosen = [status] if isinstance(status, str) else [v for v in (status or []) if v in STATUS_LABELS]
            chosen = [v for v in chosen if v in STATUS_LABELS]
            if not chosen:  # nothing picked: the main library (include_duplicates is the old way to also see near-duplicates)
                chosen = ["kept", "near_duplicate"] if include_duplicates else ["kept"]
            where.append(f"s.status IN ({','.join('?' * len(chosen))})"); args.extend(chosen)
        elif self.has_dup and not include_duplicates:
            where.append("s.is_duplicate = 0")
        if min_stars:
            where.append("s.stars >= ?"); args.append(int(min_stars))
        for column, values in (("s.license", license), ("s.language", language)):
            chosen = [values] if isinstance(values, str) else [v for v in (values or []) if v]
            if chosen and column == "s.license":
                chosen = self._license_members(chosen)
            if chosen:
                where.append(f"{column} IN ({','.join('?' * len(chosen))})"); args.extend(chosen)
        if has_scripts:
            where.append("(s.has_scripts = 1 OR s.has_references = 1)")
        if has_code:
            where.append("s.has_scripts = 1")
        if hide_bulk:
            where.append("s.bulk_repo = 0")
        return (" AND " + " AND ".join(where)) if where else "", args

    @staticmethod
    def _on_filter_table(fsql: str) -> str:
        """The same filter text, pointing at the small filter table (alias f) instead of the big one (alias s)."""
        return re.sub(r"\bs\.", "f.", fsql)

    def _run(self, match, fsql, fargs, limit=CANDIDATES):
        dup_cols = "s.is_duplicate, s.duplicate_of, " if self.has_dup else "0 AS is_duplicate, NULL AS duplicate_of, "
        dup_cols += "s.status, " if self.has_status else "CASE WHEN " + ("s.is_duplicate" if self.has_dup else "0") + " THEN 'near_duplicate' ELSE 'kept' END AS status, "
        cols = (
            "s.id, s.repo, s.path, s.name, s.description, s.tags, s.headings, s.body, s.stars, s.license, " + dup_cols +
            "s.language, s.has_scripts, s.has_references, s.bulk_repo, s.body_chars, "
            "s.duplicate_count, s.n_files, s.n_files_included, s.n_dirs, " + ("s.risk" if self.has_risk else "NULL AS risk")
        )
        try:
            if self.has_filter and limit is not None:
                # 1) rank using only ids and filter columns (no text is read), 2) fetch the full rows of the winners only
                top = self.con.execute(
                    "SELECT skills_fts.rowid AS id, -bm25(skills_fts, " + BM25_WEIGHTS + ") AS raw "
                    "FROM skills_fts JOIN skills_filter f ON f.id = skills_fts.rowid "
                    "WHERE skills_fts MATCH ?" + self._on_filter_table(fsql) + " ORDER BY raw DESC LIMIT ?",
                    [match, *fargs, limit]).fetchall()
                if not top:
                    return []
                values = ",".join(["(?,?)"] * len(top))
                args = [x for r in top for x in (r["id"], r["raw"])]
                return self.con.execute(
                    f"WITH t(id, raw) AS (VALUES {values}) SELECT {cols}, t.raw AS raw "
                    "FROM t JOIN skills s ON s.id = t.id ORDER BY t.raw DESC", args).fetchall()
            sql = (
                f"SELECT {cols}, -bm25(skills_fts, " + BM25_WEIGHTS + ") AS raw "
                "FROM skills_fts JOIN skills s ON s.id = skills_fts.rowid "
                "WHERE skills_fts MATCH ?" + fsql + " ORDER BY raw DESC LIMIT ?"
            )
            return self.con.execute(sql, [match, *fargs, -1 if limit is None else limit]).fetchall()
        except sqlite3.OperationalError:
            return []

    def _tier(self, r, stems, chosen, complete) -> int:
        name = (r["name"] or "").lower() if "name" in chosen else ""
        desc = ((r["description"] or "") + " " + (r["tags"] or "")).lower() if "description" in chosen else ""
        found = all if complete else any
        if stems and found(st in name for st in stems):
            return 0
        if stems and found(st in name + " " + desc for st in stems):
            return 1
        return 2

    def _rerank(self, rows, complete, words, fields=None):
        if not rows:
            return []
        chosen = clean_fields(fields)
        top = max(r["raw"] for r in rows) or 1.0
        stems = [(w if _CJK.search(w) else _stem(w)) for w in dict.fromkeys(words)]
        bands = list(self.BANDS_ALL if complete else self.BANDS_SOME)
        if complete and chosen != set(FIELD_COLUMNS):
            # The person picked where to look, so a match with all words in the best
            # place they picked is a full match.
            bands[[t in chosen for t in self.TIERS].index(True)] = (100, 100)
        scored = []
        for r in rows:
            where_found = {}
            for f in self.TIERS:
                if f in chosen:
                    text = " ".join(r[c] or "" for c in FIELD_COLUMNS[f]).lower()
                    where_found[f] = (sum(1 for st in stems if st in text) / len(stems)) if stems else 0.0
            cover = sum(where_found.values()) / len(where_found)
            pop = min(1.0, math.log10(1 + (r["stars"] or 0)) / 3)
            sc = (r["raw"] / top) * (1 + self.HEAD_WEIGHT * cover) * (1 + self.POP_WEIGHT * pop)
            if r["bulk_repo"] and (r["stars"] or 0) < 10:
                sc *= self.BULK_PENALTY
            share = max(0.0, min(1.0, sc / ((1 + self.HEAD_WEIGHT) * (1 + self.POP_WEIGHT))))
            tier = self._tier(r, stems, chosen, complete)
            ntoks = [(_t if _CJK.search(_t) else _stem(_t)) for _t in re.split(r"[\s_\-./]+", (r["name"] or "").lower()) if _t]
            exact = bool(complete and tier == 0 and "name" in chosen and ntoks and ntoks == stems)
            if exact:
                share = 1.0
            low, high = bands[tier]
            detail = {"low": low, "high": high, "text": round(r["raw"] / top, 3), "cover": round(cover, 3),
                      "pop": round(pop, 3), "bulk": bool(r["bulk_repo"] and (r["stars"] or 0) < 10),
                      "strength": round(share, 3),
                      "cover_by": {f: round(v, 3) for f, v in where_found.items()}}
            detail["exact_name"] = exact
            scored.append((tier, (1 if not exact else 2) * 0 + sc + (10 if exact else 0), low + (high - low) * share, r, detail))
        scored.sort(key=lambda x: (x[0], -x[1], -(x[3]["stars"] or 0), x[3]["id"]))
        return [(pct, r, self.TIERS[tier], d) for tier, _, pct, r, d in scored]

    def _found_in(self, r, regs) -> dict:
        body = (r["headings"] or "") + " " + (r["body"] or "")[:FTS_BODY_LIMIT]
        return {"name": words_found(r["name"], regs),
                "description": words_found((r["description"] or "") + " " + (r["tags"] or ""), regs),
                "body": words_found(body, regs)}

    def count(self, q, min_stars=0, license=None, language=None, has_scripts=False, hide_bulk=False,
              fields=None, include_duplicates=False, has_code=False, risk=None, status=None) -> int:
        pos, neg, _ = parse_query(q)
        if not pos and (risk or "").startswith("only") and self.has_risk:
            fsql, fargs = self._filters_sql(min_stars, license, language, has_scripts, hide_bulk, include_duplicates, has_code, risk, status)
            if self.has_filter:
                return self.con.execute("SELECT COUNT(*) FROM skills_filter f WHERE 1=1" + self._on_filter_table(fsql), fargs).fetchone()[0]
            return self.con.execute("SELECT COUNT(*) FROM skills s WHERE 1=1" + fsql, fargs).fetchone()[0]
        if not pos:
            return 0
        chosen = clean_fields(fields)
        fsql, fargs = self._filters_sql(min_stars, license, language, has_scripts, hide_bulk, include_duplicates, has_code, risk, status)
        match = build_match(pos, neg, "OR" if len(pos) > 1 else "AND", chosen)
        if self.has_filter:
            sql = ("SELECT COUNT(*) FROM skills_fts JOIN skills_filter f ON f.id = skills_fts.rowid WHERE skills_fts MATCH ?"
                   + self._on_filter_table(fsql))
        else:
            sql = "SELECT COUNT(*) FROM skills_fts JOIN skills s ON s.id = skills_fts.rowid WHERE skills_fts MATCH ?" + fsql
        try:
            return self.con.execute(sql, [match, *fargs]).fetchone()[0]
        except sqlite3.OperationalError:
            return 0

    def field_counts(self, q, **filters) -> dict:
        filters.pop("fields", None)
        return {f: self.count(q, fields=[f], **filters) for f in ("name", "description", "body")}

    def search(self, q, limit=10, min_stars=0, license=None, language=None,
               has_scripts=False, hide_bulk=False, per_repo=3, fields=None,
               include_duplicates=False, has_code=False, risk=None, status=None) -> dict:
        pos, neg, words = parse_query(q)
        if not pos and (risk or "").startswith("only") and self.has_risk:
            return self._browse_risky(q, limit, min_stars, license, language, has_scripts, hide_bulk,
                                      include_duplicates, has_code, status, risk)
        if not pos:
            return {"query": q, "results": [], "count": 0}
        chosen = clean_fields(fields)
        show_all = limit is None
        cand = None if show_all else CANDIDATES
        if show_all:
            per_repo = None
        fsql, fargs = self._filters_sql(min_stars, license, language, has_scripts, hide_bulk, include_duplicates, has_code, risk, status)
        rx = highlight_regex(words)
        regs = word_regexes(words)

        all_rows = self._run(build_match(pos, neg, "AND", chosen), fsql, fargs, cand)
        ranked = [(s, r, "all", w, d) for s, r, w, d in self._rerank(all_rows, True, words, chosen)]
        if len(pos) > 1 and (show_all or len(ranked) < limit * 2):
            seen = {r["id"] for _, r, _, _, _ in ranked}
            some = self._run(build_match(pos, neg, "OR", chosen), fsql, fargs, cand)
            some = [r for r in some if r["id"] not in seen]
            ranked += [(s, r, "some", w, d) for s, r, w, d in self._rerank(some, False, words, chosen)]

        results, per = [], {}
        for score, r, kind, where, calc in ranked:
            if per_repo is not None:
                if per.get(r["repo"], 0) >= per_repo:
                    continue
                per[r["repo"]] = per.get(r["repo"], 0) + 1
            desc = r["description"] or ""
            results.append({
                "id": r["id"], "name": r["name"], "repo": r["repo"], "path": r["path"],
                "url": f"https://github.com/{r['repo']}/blob/HEAD/{r['path']}",
                "description": highlight(desc[:300], rx),
                "snippet": make_snippet(r["body"], rx) if ("body" in chosen and not (rx and rx.search(desc))) else "",
                "stars": r["stars"], "license": r["license"], "language": r["language"],
                "has_scripts": bool(r["has_scripts"]), "has_references": bool(r["has_references"]),
                "bulk_repo": bool(r["bulk_repo"]), "body_chars": r["body_chars"],
                "copies": r["duplicate_count"], "match": kind,
                "is_duplicate": bool(r["is_duplicate"]), "duplicate_of": r["duplicate_of"] or "",
                "status": r["status"], "status_label": STATUS_LABELS.get(r["status"], r["status"]),
                "n_files": r["n_files"], "n_files_included": r["n_files_included"], "n_dirs": r["n_dirs"],
                "score": max(1, min(100, int(round(score)))),
                "match_in": where, "calc": calc,
                "found_in": self._found_in(r, regs),
                "risk": self.risk(r["id"], r["body"], r["has_scripts"] or r["n_files"], r["risk"]),
            })
            if not show_all and len(results) >= limit:
                break
        return {"query": q, "mode": "all words first, then some words",
                "results": results, "count": len(results),
                "candidates": len(all_rows), "fields": sorted(chosen)}

    def _browse_risky(self, q, limit, min_stars, license, language, has_scripts, hide_bulk, include_duplicates, has_code,
                      status=None, risk=None):
        """Every flagged skill, most-starred first, for when someone wants the list without a search word."""
        fsql, fargs = self._filters_sql(min_stars, license, language, has_scripts, hide_bulk,
                                        include_duplicates, has_code, risk or "only", status)
        sql = ("SELECT s.id, s.repo, s.path, s.name, s.description, s.stars, s.license, s.language, "
               "s.has_scripts, s.has_references, s.bulk_repo, s.body_chars, s.duplicate_count, "
               "s.n_files, s.n_files_included, s.n_dirs, s.risk, "
               + ("s.is_duplicate, s.duplicate_of" if self.has_dup else "0 AS is_duplicate, NULL AS duplicate_of")
               + (", s.status" if self.has_status else ", 'kept' AS status")
               + " FROM skills s WHERE 1=1" + fsql + " ORDER BY s.stars DESC, s.id")
        args = list(fargs)
        if limit is not None:
            sql += " LIMIT ?"; args.append(int(limit))
        results = []
        for r in self.con.execute(sql, args):
            results.append({
                "id": r["id"], "name": r["name"], "repo": r["repo"], "path": r["path"],
                "url": f"https://github.com/{r['repo']}/blob/HEAD/{r['path']}",
                "description": (r["description"] or "")[:300].replace("&", "&amp;").replace("<", "&lt;"),
                "snippet": "", "stars": r["stars"], "license": r["license"], "language": r["language"],
                "has_scripts": bool(r["has_scripts"]), "has_references": bool(r["has_references"]),
                "bulk_repo": bool(r["bulk_repo"]), "body_chars": r["body_chars"],
                "copies": r["duplicate_count"], "match": "all",
                "is_duplicate": bool(r["is_duplicate"]), "duplicate_of": r["duplicate_of"] or "",
                "status": r["status"], "status_label": STATUS_LABELS.get(r["status"], r["status"]),
                "n_files": r["n_files"], "n_files_included": r["n_files_included"], "n_dirs": r["n_dirs"],
                "score": 0, "match_in": {}, "calc": None, "found_in": {},
                "risk": self._tag([x for x in (r["risk"] or "").split("\n") if x]),
            })
        return {"query": q, "mode": "flagged skills", "results": results, "count": len(results),
                "candidates": len(results), "fields": [], "browse": True}

    def get(self, skill_id: int):
        r = self.con.execute(
            "SELECT id, repo, path, name, description, content, stars, license, language, "
            "has_scripts, has_references, bulk_repo, body_chars, n_files, n_files_included, n_dirs"
            + (", status, duplicate_of" if self.has_status else "")
            + " FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
        if not r:
            return None
        d = dict(r)
        stored = self.con.execute("SELECT risk FROM skills WHERE id = ?", (d["id"],)).fetchone()[0] if self.has_risk else None
        d["risk"] = self.risk(d["id"], d["content"], d["has_scripts"] or d["n_files"], stored)
        return d

    def _tag(self, reasons):
        from .risk import tag_reasons
        return tag_reasons(reasons)

    def risk(self, skill_id: int, text: str, has_files, stored=None) -> list[str]:
        return self._tag(self._risk_raw(skill_id, text, has_files, stored))

    def _risk_raw(self, skill_id: int, text: str, has_files, stored=None) -> list[str]:
        """Why this skill looks unsafe (empty list = nothing obvious). Read from the index when it was
        scanned at build time; otherwise scanned now (old databases)."""
        if self.has_risk and stored is not None:
            return [x for x in stored.split("\n") if x]
        cache = self.__dict__.setdefault("_risk_cache", {})
        if skill_id in cache:
            return cache[skill_id]
        from .risk import scan_skill
        r = self.con.execute("SELECT name, description, path FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
        fl = []
        if has_files:
            fl = [(f["name"], f["content"]) for f in self.con.execute(
                "SELECT name, content FROM skill_files WHERE skill_id = ? AND is_dir = 0 AND content IS NOT NULL",
                (self._files_of(skill_id),))]
        found = scan_skill(r["name"] if r else "", r["description"] if r else "", r["path"] if r else "", text or "", fl)
        cache[skill_id] = found
        return found

    def _files_of(self, skill_id: int) -> int:
        """An exact copy has no files of its own: it shows the files of the skill it copies."""
        if not self.has_source:
            return int(skill_id)
        r = self.con.execute("SELECT COALESCE(source_id, id) FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
        return r[0] if r else int(skill_id)

    def list_files(self, skill_id: int) -> list[dict]:
        skill_id = self._files_of(skill_id)
        return [{"name": f["name"], "size": f["size"], "included": bool(f["included"]), "dir": bool(f["is_dir"])}
                for f in self.con.execute(
                    "SELECT name, size, is_dir, (content IS NOT NULL) AS included FROM skill_files "
                    "WHERE skill_id = ? ORDER BY is_dir, name", (int(skill_id),))]

    def get_file(self, skill_id: int, name: str):
        skill_id = self._files_of(skill_id)
        r = self.con.execute("SELECT name, size, content FROM skill_files WHERE skill_id = ? AND name = ? AND is_dir = 0",
                             (int(skill_id), name)).fetchone()
        return dict(r) if r else None

    @staticmethod
    def folder_url(s: dict) -> str:
        folder = posixpath.dirname(s["path"])
        base = f"https://github.com/{s['repo']}"
        return f"{base}/tree/HEAD/{folder}" if folder else base

    def _add_folder(self, z: zipfile.ZipFile, prefix: str, s: dict) -> None:
        z.writestr(f"{prefix}/SKILL.md", s["content"] or "")
        missing = []
        for f in self.con.execute("SELECT name, size, content, is_dir FROM skill_files WHERE skill_id = ? ORDER BY is_dir, name",
                                  (self._files_of(s["id"]),)):
            rel = safe_zip_name(f["name"])
            if not rel or rel.lower() == "skill.md":
                continue
            if f["is_dir"]:
                missing.append((rel + "/   (sub-folder, contents not in dataset)", None))
            elif f["content"] is None:
                missing.append((rel, f["size"] or 0))
            else:
                z.writestr(f"{prefix}/{rel}", f["content"])
        if missing:
            lines = ["These files belong to this skill but were not captured in the dataset.",
                     "Get them from GitHub: " + self.folder_url(s), ""]
            lines += [name if size is None else f"{name}  ({size:,} bytes)" for name, size in missing]
            z.writestr(f"{prefix}/_NOT_INCLUDED.txt", "\n".join(lines) + "\n")

    def folder_zip(self, skill_id: int) -> bytes:
        s = self.get(skill_id)
        if not s:
            raise KeyError(skill_id)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            self._add_folder(z, re.sub(r"[^\w.-]+", "_", s["name"])[:60] or "skill", s)
        return buf.getvalue()

    def make_zip(self, ids: list[int], with_files: bool = True) -> bytes:
        buf = io.BytesIO()
        used = set()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for n, sid in enumerate(ids, 1):
                s = self.get(sid)
                if not s:
                    continue
                base = re.sub(r"[^\w.-]+", "_", f"{n:02d}-{s['name']}__{s['repo']}")[:110]
                while base.lower() in used:
                    base += "_"
                used.add(base.lower())
                if with_files:
                    self._add_folder(z, base, s)
                else:
                    z.writestr(f"{base}/SKILL.md", s["content"] or "")
        return buf.getvalue()


def safe_zip_name(name: str) -> str:
    parts = [p for p in re.split(r"[\\/]+", name or "") if p not in ("", ".", "..") and ":" not in p]
    return "/".join(parts)
