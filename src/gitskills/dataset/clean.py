from __future__ import annotations

import hashlib
import heapq
import re
import unicodedata
import zlib
from collections import Counter, defaultdict

STUB_MAX_CHARS = 200
STUB_MAX_CHARS_CJK = 80
BULK_REPO_MIN = 50
SHINGLE_WORDS = 4
SKETCH_K = 4
DUP_JACCARD = 0.90
MAX_BUCKET = 2_000  # a shared phrase can put thousands of skills in one bucket; comparing all pairs would never finish

TEST_DIRS = {
    "test", "tests", "__tests__", "fixtures", "fixture", "__fixtures__",
    "testdata", "test-data", "snapshots",
}
PACKAGE_DIRS = {"node_modules", "site-packages"}
MALICIOUS_DIRS = {"malware", "malicious"}

_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")

_INVISIBLE = dict.fromkeys(map(ord, "​⁠﻿"), None)


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").translate(_INVISIBLE)
    s = "\n".join(line.rstrip() for line in s.split("\n"))
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s or "").translate(_INVISIBLE)).strip()


def normalize_record(p: dict) -> dict:
    p = dict(p)
    p["body"] = normalize_text(p["body"])
    p["body_chars"] = len(p["body"])
    p["name"] = _one_line(p["name"])
    p["description"] = _one_line(p["description"])
    p["sections"] = [
        {"level": s["level"], "title": _one_line(s["title"]), "text": normalize_text(s["text"])}
        for s in p.get("sections", [])
    ]
    return p


def is_stub(p: dict) -> bool:
    if p["body_chars"] >= STUB_MAX_CHARS:  # longest possible limit: cannot be a stub, skip the copy below
        return False
    body = p["body"]
    letters = re.sub(r"\s", "", body)
    limit = STUB_MAX_CHARS
    if letters and len(_CJK.findall(letters)) / len(letters) > 0.3:
        limit = STUB_MAX_CHARS_CJK
    return p["body_chars"] < limit


def junk_path_reason(path: str):
    ancestors = [x.lower() for x in path.split("/")[:-2]]
    for part in ancestors:
        if part in TEST_DIRS:
            return "test_or_vendor_path", part
        if part in PACKAGE_DIRS:
            return "test_or_vendor_path", part
        if part in MALICIOUS_DIRS:
            return "malicious_sample", part
    return None


def shingles(text: str) -> set[int]:
    toks = re.findall(r"\w+", text.lower())
    if len(toks) < 30:
        s = re.sub(r"\s+", "", text.lower())
        grams = {s[i:i + 6] for i in range(max(1, len(s) - 5))}
    else:
        n = SHINGLE_WORDS
        grams = {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}
    return {zlib.crc32(g.encode("utf-8", "replace")) for g in grams}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def duplicate_groups(bodies: list[str]) -> list[list[int]]:
    n = len(bodies)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    exact, sketch, size = [], [], []
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for i, body in enumerate(bodies):
        canon = re.sub(r"\s+", " ", body.lower()).strip()
        digest = hashlib.sha1(canon.encode("utf-8", "replace")).hexdigest()
        exact.append(digest)
        sh = shingles(body)
        size.append(len(sh))
        sk = heapq.nsmallest(SKETCH_K, sh)
        sketch.append(sk)
        buckets[("h", digest)].append(i)
        for v in sk:
            buckets[("s", v)].append(i)

    cache: dict[int, set] = {}

    def sh_of(i):
        if i not in cache:
            cache[i] = shingles(bodies[i])
        return cache[i]

    rejected: set[tuple[int, int]] = set()
    for idxs in buckets.values():
        if len(idxs) < 2:
            continue
        if len(idxs) > MAX_BUCKET:  # only on very large collections: compare each skill with its 20 nearest in size
            order = sorted(idxs, key=lambda k: size[k])
            pairs = ((order[x], order[y]) for x in range(len(order)) for y in range(x + 1, min(x + 21, len(order))))
        else:
            pairs = ((idxs[x], idxs[y]) for x in range(len(idxs)) for y in range(x + 1, len(idxs)))
        for i, j in pairs:
            if find(i) == find(j) or (i, j) in rejected:
                continue
            if exact[i] == exact[j]:
                union(i, j)
                continue
            lo, hi = sorted((size[i], size[j]))
            if hi == 0 or lo / hi < DUP_JACCARD:
                rejected.add((i, j))
                continue
            if jaccard(sh_of(i), sh_of(j)) >= DUP_JACCARD:
                union(i, j)
            else:
                rejected.add((i, j))

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    return [g for g in groups.values() if len(g) > 1]


def keeper_key(p: dict):
    return (
        p["stars"], p["frontmatter_status"] == "yaml",
        p["description_source"] == "frontmatter", p["body_chars"],
    )


SET_ASIDE_STATUS = {"stub": "stub", "test_or_vendor_path": "test_or_vendor", "malicious_sample": "malware"}


def clean(records, set_aside=None):
    """Returns (kept, removed, summary, duplicates). When a list is passed as `set_aside`, the full records of
    the skills dropped as stub / test_or_vendor_path / malicious_sample are appended to it (with a `status`),
    so the search index can still include them."""
    removed: list[dict] = []
    duplicates: list[dict] = []

    def drop(p, reason, detail="", dup_of=None):
        removed.append({
            "repo": p["repo"], "path": p["path"], "name": p["name"], "stars": p["stars"],
            "body_chars": p["body_chars"], "reason": reason, "detail": detail,
            "duplicate_of": dup_of, "preview": p["body"][:160].replace("\n", " "),
        })

    survivors = []
    for raw in records:
        p = normalize_record(raw)
        if is_stub(p):
            drop(p, "stub", f"body {p['body_chars']} chars (< {STUB_MAX_CHARS})")
            if set_aside is not None:
                set_aside.append(dict(p, status="stub", duplicate_count=0, also_in=[]))
            continue
        junk = junk_path_reason(p["path"])
        if junk:
            reason, folder = junk
            drop(p, reason, f"inside '{folder}/' folder")
            if set_aside is not None:
                set_aside.append(dict(p, status=SET_ASIDE_STATUS[reason], duplicate_count=0, also_in=[]))
            continue
        survivors.append(p)

    kept: list[dict] = []
    dup_member = set()
    for group in duplicate_groups([p["body"] for p in survivors]):
        members = sorted(group, key=lambda i: keeper_key(survivors[i]), reverse=True)
        best = survivors[members[0]]
        copies = [survivors[i] for i in members[1:]]
        best["duplicate_count"] = len(copies)
        best["also_in"] = sorted({c["repo"] for c in copies if c["repo"] != best["repo"]})[:10]
        for i in members[1:]:
            dup_member.add(i)
            drop(survivors[i], "duplicate", "near-identical body", f"{best['repo']}/{best['path']}")
            duplicates.append(dict(survivors[i], is_duplicate=True, duplicate_of=f"{best['repo']}/{best['path']}",
                                   duplicate_count=0, also_in=[]))

    for i, p in enumerate(survivors):
        if i in dup_member:
            continue
        p.setdefault("duplicate_count", 0)
        p.setdefault("also_in", [])
        kept.append(p)

    per_repo = Counter(p["repo"] for p in kept)
    for p in kept + duplicates + (set_aside or []):
        p["repo_skill_count"] = per_repo[p["repo"]]
        p["bulk_repo"] = per_repo[p["repo"]] >= BULK_REPO_MIN

    reasons = Counter(r["reason"] for r in removed)
    summary = {
        "kept": len(kept),
        "removed": len(removed),
        "removed_by_reason": dict(reasons),
        "duplicates_kept_for_search": len(duplicates),
        "bulk_repos": sum(1 for r, c in per_repo.items() if c >= BULK_REPO_MIN),
        "skills_in_bulk_repos": sum(c for c in per_repo.values() if c >= BULK_REPO_MIN),
    }
    return kept, removed, summary, duplicates
