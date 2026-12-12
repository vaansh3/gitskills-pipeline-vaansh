from __future__ import annotations

import re
from pathlib import PurePosixPath

import yaml

FM_RE = re.compile(r"\A﻿?\s*---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)(.*)\Z", re.S)
KEY_RE = re.compile(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.M)
FENCE_RE = re.compile(r"^```.*?^```", re.M | re.S)


def _strip(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v.strip()


def _lenient_fields(block: str) -> dict:
    out: dict[str, str] = {}
    key = None
    mode = None
    for line in block.splitlines():
        m = KEY_RE.match(line) if not line.startswith((" ", "\t")) else None
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val in (">", ">-", ">+", "|", "|-", "|+", ""):
                mode, out[key] = val, ""
            else:
                mode, out[key] = None, _strip(val)
        elif key and line.strip():
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


def parse_frontmatter(text: str):
    m = FM_RE.match(text)
    if not m:
        return {}, text, "none"
    block, body = m.group(1), m.group(2)
    try:
        data = yaml.safe_load(block)
        if isinstance(data, dict):
            return {str(k): v for k, v in data.items()}, body, "yaml"
    except yaml.YAMLError:
        pass
    fields = _lenient_fields(block)
    return (fields, body, "recovered") if fields else ({}, body, "none")


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return re.sub(r"\s+", " ", str(v)).strip()


def _tags(fields: dict) -> list[str]:
    raw = fields.get("tags") or fields.get("keywords") or []
    if isinstance(raw, str):
        raw = re.split(r"[,\[\]]", raw)
    elif isinstance(raw, dict):
        raw = list(raw.keys())
    elif not isinstance(raw, (list, tuple, set)):
        raw = [raw]
    out = []
    for t in raw:
        t = str(t).strip().strip("\"'").strip()
        if t:
            out.append(t)
    return out


def first_paragraph(body: str, limit: int = 300) -> str:
    masked = FENCE_RE.sub("", body)
    for para in re.split(r"\n\s*\n", masked):
        para = para.strip()
        if not para or para.startswith(("#", "|", "---", "<", "![")):
            continue
        para = re.sub(r"\s+", " ", para)
        para = re.sub(r"[*_`]+", "", para)
        if len(para) >= 20:
            return para[:limit].rstrip()
    return ""


def folder_name(path: str) -> str:
    parts = PurePosixPath(path).parts
    return parts[-2] if len(parts) > 1 else ""


def first_heading(body: str) -> str:
    m = HEADING_RE.search(FENCE_RE.sub("", body))
    return m.group(2).strip() if m else ""


def split_sections(body: str) -> list[dict]:
    masked = FENCE_RE.sub(lambda m: " " * len(m.group(0)), body)
    marks = [(m.start(), m.end(), len(m.group(1)), m.group(2).strip())
             for m in HEADING_RE.finditer(masked)]
    sections = []
    for i, (s, e, level, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(body)
        sections.append({"level": level, "title": title, "text": body[e:end].strip()})
    return sections


def sanitize(text: str) -> tuple[str, bool]:
    fixed = text.encode("utf-8", "replace").decode("utf-8")
    return fixed, fixed != text


def _clean_obj(o):
    if isinstance(o, str):
        return sanitize(o)[0]
    if isinstance(o, list):
        return [_clean_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: _clean_obj(v) for k, v in o.items()}
    return o


def parse_skill(rec: dict) -> dict:
    return _clean_obj(_parse_skill(rec))


def _parse_skill(rec: dict) -> dict:
    text, bad_unicode = sanitize((rec.get("content") or "").replace("\r\n", "\n"))
    fields, body, status = parse_frontmatter(text)

    name = _text(fields.get("name")) or _text(rec.get("db_name"))
    name_source = "frontmatter" if _text(fields.get("name")) else ("database" if name else "")
    if not name:
        h = first_heading(body)
        if h:
            name, name_source = h, "heading"
        elif folder_name(rec["path"]):
            name, name_source = folder_name(rec["path"]), "folder"
    desc, desc_source = _text(fields.get("description")), "frontmatter"
    if not desc:
        desc, desc_source = _text(rec.get("db_description")), "database"
    if not desc:
        desc = first_paragraph(body)
        desc_source = "body" if desc else "missing"

    return {
        "repo": rec["repo_full_name"], "path": rec["path"], "file_sha": rec["file_sha"],
        "name": name, "name_source": name_source, "description": desc, "description_source": desc_source,
        "tags": _tags(fields), "category": _text(fields.get("category")),
        "license_fm": _text(fields.get("license")), "version": _text(fields.get("version")),
        "frontmatter_status": status, "frontmatter_keys": sorted(fields),
        "body": body.strip(), "body_chars": len(body.strip()),
        "sections": split_sections(body),
        "stars": rec.get("stars") or 0, "forks": rec.get("forks") or 0,
        "language": rec.get("language") or "", "license": rec.get("license") or "",
        "pushed_at": rec.get("pushed_at"), "first_commit_at": rec.get("first_commit_at"),
        "has_scripts": bool(rec.get("has_scripts")), "has_references": bool(rec.get("has_references")),
        "location_class": rec.get("location_class"), "bad_unicode": bad_unicode,
    }
