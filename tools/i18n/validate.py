#!/usr/bin/env python3
"""
validate.py - strict syntax guard for translated JSON (zh-CN).

Exit code 0 only if there are ZERO errors. inject_and_build.py refuses to run otherwise.

Checks per entry that has a non-empty `target`:
  E01 control characters / U+FFFD / newline inside a single-line entry
  E02 `[+ ... +]` interpolations: same multiset, same names, same qdisplay (order may change)
  E03 `[? ... ?]` inline conditionals: same count, same condition expressions (order may change)
  E04 `{! ... !}` blocks: same count; code blocks byte-identical; HTML blocks identical
      once visible text and title="..." values are blanked (tags/attrs/classes untouched)
  E05 `@scene_id` references identical (multiset)
  E06 raw HTML tags outside {! !}: same skeleton
  E07 Markdown emphasis markers (* and _ runs) same count
  E08 untranslated residue: target == source, or no CJK at all while source has English words
  E09 per-type rules (e.g. date_format directives, qdisplay non-empty)
Plus global checks:
  G01 JSON entry no longer matches the current source/ (stale -> re-run extract.py)
  G02 info.dry is not touched (title/author must stay English; they form localStorage keys)
Warnings (errors with --strict): W01 leftover Latin words inside translated text,
  W02 status=fuzzy (source changed upstream, needs human re-check),
  W03 untranslated entries (errors unless --allow-untranslated)

Usage:
  python tools/i18n/validate.py [--allow-untranslated] [--strict] [--identity] [--json report.json]
  --identity : pretend target := source (used by the round-trip test)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple

from common import (
    I18N_DIR,
    QDISPLAYS_JSON,
    SCENES_JSON,
    SOURCE_DIR,
    UI_JSON,
    DYNAMIC_JSON,
    build_entries_for_file,
    iter_qdisplay_files,
    iter_scene_files,
    load_json,
    read_text_lf,
)

INTERP_RE = re.compile(r"\[\+(.*?)\+\]", re.S)
COND_OPEN = "[?"
COND_CLOSE = "?]"
BLOCK_RE = re.compile(r"\{!(.*?)!\}", re.S)
AT_REF_RE = re.compile(r"@[A-Za-z0-9_.\-]+")
HTML_TAG_RE = re.compile(r"<[^>]*>")
TITLE_ATTR_RE = re.compile(r'(\btitle\s*=\s*")([^"]*)(")')
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd\u200b\u200c\u200d\u2060\ufeff]")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’\-]{2,}")
URL_RE = re.compile(r"https?://\S+")
EMPH_RE = re.compile(r"\*+|__+")
STRFMT_RE = re.compile(r"%[-_0^#]?[a-zA-Z]")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


def interpolations(text: str) -> List[str]:
    return sorted(_norm(m.group(1)) for m in INTERP_RE.finditer(text))


def conditions(text: str) -> Tuple[List[str], Optional[str]]:
    """
    Return (sorted list of condition expressions, error-or-None).
    Handles nesting of [? ... ?]. A condition is the text between '[?' and the first ':'
    that is not inside a nested [+ +] / {! !}.
    """
    conds: List[str] = []
    depth = 0
    i = 0
    n = len(text)
    stack: List[int] = []
    while i < n:
        if text.startswith(COND_OPEN, i):
            stack.append(i + 2)
            depth += 1
            i += 2
            continue
        if text.startswith(COND_CLOSE, i):
            if not stack:
                return conds, "unbalanced '?]' without matching '[?'"
            start = stack.pop()
            body = text[start:i]
            # strip nested protected pieces before locating the separating colon
            masked = re.sub(r"\[\+.*?\+\]", lambda m: " " * len(m.group(0)), body, flags=re.S)
            masked = re.sub(r"\{!.*?!\}", lambda m: " " * len(m.group(0)), masked, flags=re.S)
            colon = masked.find(":")
            if colon == -1:
                return conds, f"conditional without ':' -> {_norm(body)[:60]!r}"
            conds.append(_norm(body[:colon]))
            i += 2
            continue
        i += 1
    if stack:
        return conds, "unclosed '[?'"
    return sorted(conds), None


def html_skeleton(block: str) -> str:
    """Blank visible text & title values in an HTML-ish {! !} block, keep tags/attrs."""
    s = TITLE_ATTR_RE.sub(r"\1\3", block)
    parts = re.split(r"(<[^>]*>)", s)
    out = []
    for p in parts:
        if p.startswith("<") and p.endswith(">"):
            out.append(re.sub(r"\s+", " ", p))
        else:
            # keep interpolations/conditionals (they are checked separately)
            out.append("")
    return "".join(out)


def is_code_block(block: str) -> bool:
    """Heuristic: block with no HTML tags is treated as code (must be byte-identical)."""
    return "<" not in block


def blocks(text: str) -> List[str]:
    return [m.group(1) for m in BLOCK_RE.finditer(text)]


def raw_tags_outside_blocks(text: str) -> List[str]:
    stripped = BLOCK_RE.sub("", text)
    # Strip [+ ... +] and [? cond : opener expressions before scanning for HTML tags so '<'/'<=' and '>'
    # inside Dendry conditions are never misread as a <...> HTML tag spanning across prose.
    stripped = INTERP_RE.sub(" ", stripped)
    stripped = re.sub(r"\[\?[^:\]]*?:", " ", stripped)
    return sorted(re.sub(r"\s+", " ", t) for t in HTML_TAG_RE.findall(stripped))


def visible_text(text: str) -> str:
    """Text a player would read: drop code-ish protected spans, keep title attr values."""
    titles = " ".join(m.group(2) for m in TITLE_ATTR_RE.finditer(text))
    t = INTERP_RE.sub(" ", text)
    # remove "[? cond :" openers and "?]" closers
    t = re.sub(r"\[\?[^:\]]*?:", " ", t)
    t = t.replace("?]", " ")
    t = t.replace("{!", " ").replace("!}", " ")
    t = HTML_TAG_RE.sub(" ", t)
    t = URL_RE.sub(" ", t)
    return t + " " + titles


def load_allowlist() -> set:
    path = I18N_DIR / "latin_allowlist.txt"
    words = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                words.add(line.lower())
    return words


def latin_residue(text: str, allow: set) -> List[str]:
    res = []
    for w in LATIN_WORD_RE.findall(visible_text(text)):
        if w.isupper() or w.lower() in allow:
            continue
        res.append(w)
    return res


def validate_pair(entry: dict, source: str, target: str, allow: set, identity: bool) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for one entry."""
    errs: List[str] = []
    warns: List[str] = []
    etype = entry["type"]

    if CTRL_RE.search(target):
        errs.append("E01 contains control/invisible/replacement characters")
    if "\n" in target or "\r" in target:
        errs.append("E01 contains a newline (entries are single-line)")

    if etype == "chart" and entry["scene_id"] == "date_format":
        if sorted(STRFMT_RE.findall(source)) != sorted(STRFMT_RE.findall(target)) and not re.search(r"%[-_0^#]?[a-zA-Z]", target):
            errs.append("E09 date_format must contain a d3 time directive (e.g. %Y, %-m)")
        return errs, warns
    if etype in ("css", "meta", "js", "alert", "dom_id", "dom_class", "chart", "dynamic", "qdisplay"):
        if not target.strip():
            errs.append("E09 empty target")
        # these types carry no inline syntax, but must not introduce any
        if INTERP_RE.search(target) or "{!" in target or "[?" in target:
            errs.append("E09 UI/qdisplay target must not contain Dendry/inline-code syntax")
        if etype == "qdisplay" or etype == "dynamic":
            return errs, warns
        # for UI strings only syntax + control char checks apply
        return errs, warns

    # --- scene text rules ---
    if interpolations(source) != interpolations(target):
        sx = Counter(interpolations(source))
        tx = Counter(interpolations(target))
        missing = sorted((sx - tx).elements())
        extra = sorted((tx - sx).elements())
        errs.append(f"E02 interpolation mismatch missing={missing} extra={extra}")

    sc, serr = conditions(source)
    tc, terr = conditions(target)
    if terr:
        errs.append(f"E03 target conditional syntax: {terr}")
    if serr is None and terr is None and sc != tc:
        errs.append(f"E03 conditional mismatch source={sc} target={tc}")
    if target.count(COND_OPEN) != source.count(COND_OPEN) or target.count(COND_CLOSE) != source.count(COND_CLOSE):
        errs.append("E03 number of [? / ?] delimiters changed")

    sb, tb = blocks(source), blocks(target)
    if len(sb) != len(tb):
        errs.append(f"E04 number of {{! !}} blocks changed ({len(sb)} -> {len(tb)})")
    else:
        for i, (a, b) in enumerate(zip(sb, tb)):
            if is_code_block(a):
                if a != b:
                    errs.append(f"E04 code block #{i} modified: {a.strip()[:50]!r} -> {b.strip()[:50]!r}")
            else:
                if html_skeleton(a) != html_skeleton(b):
                    errs.append(f"E04 HTML block #{i} structure/attributes modified")
    if target.count("{!") != source.count("{!") or target.count("!}") != source.count("!}"):
        errs.append("E04 {! / !} delimiter count changed")

    if sorted(AT_REF_RE.findall(source)) != sorted(AT_REF_RE.findall(target)):
        errs.append(f"E05 @scene references changed {AT_REF_RE.findall(source)} -> {AT_REF_RE.findall(target)}")

    if raw_tags_outside_blocks(source) != raw_tags_outside_blocks(target):
        errs.append("E06 raw HTML tags outside {! !} changed")

    def emph(s: str) -> Counter:
        s = BLOCK_RE.sub("", INTERP_RE.sub("", s))
        return Counter(EMPH_RE.findall(s))

    if emph(source) != emph(target):
        errs.append(f"E07 emphasis markers changed {dict(emph(source))} -> {dict(emph(target))}")

    if not identity:
        if target.strip() == source.strip() and LATIN_WORD_RE.search(visible_text(source)):
            errs.append("E08 target identical to source (untranslated)")
        elif not CJK_RE.search(visible_text(target)) and latin_residue(source, set()):
            # allow pure-symbol/acronym-only strings
            if latin_residue(target, allow):
                errs.append(f"E08 no CJK in target but Latin words remain: {latin_residue(target, allow)[:5]}")
        else:
            lr = latin_residue(target, allow)
            if lr:
                warns.append(f"W01 leftover Latin words: {sorted(set(lr))[:8]}")
    return errs, warns


def collect_current_source() -> Dict[str, dict]:
    cur: Dict[str, dict] = {}
    for p in list(iter_scene_files()) + list(iter_qdisplay_files()):
        for e in build_entries_for_file(p):
            cur[e["id"]] = e
    return cur


def validate_all(args) -> int:
    allow = load_allowlist()
    cur = collect_current_source()
    errors: List[dict] = []
    warnings: List[dict] = []
    untranslated = 0
    checked = 0
    seen_ids = set()

    def add(kind: str, entry: dict, msgs: Iterable[str]):
        for m in msgs:
            rec = {"id": entry["id"], "file": entry.get("file"), "scene_id": entry.get("scene_id"),
                   "type": entry.get("type"), "msg": m}
            (errors if kind == "E" else warnings).append(rec)

    for label, path in (("scenes", SCENES_JSON), ("qdisplays", QDISPLAYS_JSON), ("ui", UI_JSON), ("dynamic", DYNAMIC_JSON)):
        doc = load_json(path, None)
        if doc is None:
            if label in ("scenes", "qdisplays"):
                errors.append({"id": label, "msg": f"G01 missing {path}; run extract.py"})
            continue
        for e in doc["entries"]:
            status = e.get("status", "new")
            if status == "obsolete":
                continue
            if label in ("scenes", "qdisplays"):
                seen_ids.add(e["id"])
                c = cur.get(e["id"])
                if c is None or c["source"] != e["source"]:
                    add("E", e, ["G01 entry is stale vs current source/ (run extract.py to merge upstream changes)"])
                    continue
            source = e["source"]
            target = source if args.identity else (e.get("target") or "")
            if not target.strip():
                untranslated += 1
                continue
            checked += 1
            if status == "fuzzy" and not args.identity:
                add("W", e, ["W02 source changed upstream; re-review this translation"])
            errs, warns = validate_pair(e, source, target, allow, args.identity or status == "keep")
            add("E", e, errs)
            add("W", e, warns)

    # entries in source that are missing from the JSON entirely
    for eid, c in cur.items():
        if eid not in seen_ids:
            errors.append({"id": eid, "file": c["file"], "msg": "G01 new source text not in JSON (run extract.py)"})

    # G02: info.dry untouched & never extracted
    info = read_text_lf(SOURCE_DIR / "info.dry")
    if "title: Social Democracy: An Alternate History" not in info or "author: Autumn Chen" not in info:
        errors.append({"id": "info.dry", "msg": "G02 source/info.dry title/author changed; this breaks localStorage/save keys"})

    if untranslated:
        rec = {"id": "*", "msg": f"W03 {untranslated} entries untranslated"}
        if args.allow_untranslated:
            warnings.append(rec)
        else:
            errors.append(rec)

    if args.strict:
        errors.extend(w for w in warnings if not w["msg"].startswith("W03"))
        warnings = [w for w in warnings if w["msg"].startswith("W03")]

    for e in errors[: args.max_print]:
        loc = f"{e.get('file','')}::{e.get('scene_id','')}" if e.get("file") else ""
        print(f"ERROR {loc} [{e.get('type','')}] {e['msg']}\n      id={e['id']}")
    if len(errors) > args.max_print:
        print(f"... {len(errors) - args.max_print} more errors (see --json)")
    for w in warnings[: min(args.max_print, 20)]:
        print(f"warn  {w.get('file','')}::{w.get('scene_id','')} {w['msg']}")
    print(f"\nchecked={checked} untranslated={untranslated} errors={len(errors)} warnings={len(warnings)}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"errors": errors, "warnings": warnings}, fh, ensure_ascii=False, indent=2)
    return 1 if errors else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow-untranslated", action="store_true", help="do not fail on empty targets (dev builds)")
    ap.add_argument("--strict", action="store_true", help="treat warnings (leftover Latin, fuzzy) as errors")
    ap.add_argument("--identity", action="store_true", help="validate target := source (round-trip test)")
    ap.add_argument("--json", help="write full report to this path")
    ap.add_argument("--max-print", type=int, default=50)
    args = ap.parse_args()
    return validate_all(args)


if __name__ == "__main__":
    raise SystemExit(main())
