#!/usr/bin/env python3
"""
roundtrip_test.py - lossless round-trip acceptance gate.

  1. parser identity: parse -> reconstruct == original, every .dry file under source/
  2. fill target := source for ALL extracted entries, write into .build_zh/roundtrip/source,
     compare file-by-file (bytes) with source/  -> no syntax damage, no content loss, no extra/missing files
  3. validate.py --identity must report 0 errors
  4. validator self-test: deliberately corrupt synthetic translations and make sure each class of
     breakage is detected (interpolation, conditional, @ref, {! !}, control char, untranslated)
  5. dendrynexus compiles BOTH original source (baseline) and the round-tripped source;
     the compiled game.json files must be byte-identical.

Exit code 0 == all gates passed.
Usage: python tools/i18n/roundtrip_test.py [--skip-compile]
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys

from common import (
    BUILD_DIR,
    I18N_DIR,
    SOURCE_DIR,
    iter_qdisplay_files,
    iter_scene_files,
    parse_source_file,
    read_text_lf,
)
from dendry_parser import reconstruct
from inject_and_build import collect_translations, materialize_source, run_npm_compile, run_validate
from validate import validate_pair


def step(n, title: str) -> None:
    print(f"\n=== [{n}] {title}")


def sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def gate_parser() -> bool:
    bad = 0
    total = 0
    for p in list(iter_scene_files()) + list(iter_qdisplay_files()):
        rel, segs = parse_source_file(p)
        total += 1
        if reconstruct(segs) != read_text_lf(p):
            bad += 1
            print("  MISMATCH", rel)
    print(f"  parser identity: {total} files, {bad} mismatches")
    return bad == 0


def gate_fill_and_compare() -> bool:
    # NOTE: requires scenes.json/qdisplays.json produced by extract.py
    tr = collect_translations(identity=True)
    dest = BUILD_DIR / "roundtrip" / "source"
    materialize_source(dest, tr)
    src_files = {p.relative_to(SOURCE_DIR).as_posix(): p for p in SOURCE_DIR.rglob("*") if p.is_file()}
    dst_files = {p.relative_to(dest).as_posix(): p for p in dest.rglob("*") if p.is_file()}
    ok = True
    for rel in sorted(set(src_files) | set(dst_files)):
        if rel not in dst_files:
            print("  MISSING in roundtrip:", rel); ok = False
        elif rel not in src_files:
            print("  EXTRA in roundtrip:", rel); ok = False
        elif sha(src_files[rel]) != sha(dst_files[rel]):
            print("  DIFFERENT:", rel); ok = False
    print(f"  {len(src_files)} source files vs {len(dst_files)} round-tripped files, entries filled: {len(tr)} -> "
          f"{'IDENTICAL' if ok else 'DIFFERENCES FOUND'}")
    return ok


def gate_validator_selftest() -> bool:
    allow = set()
    cases = [
        ("interpolation renamed", "body", "Taxes are [+ tax_rate +]%.", "税率是 [+ tax_rates +]%。", "E02"),
        ("interpolation dropped", "body", "You have [+ money +] marks.", "你有一些马克。", "E02"),
        ("conditional condition altered", "body", "[? if spd_prussia = 1 : is ?] strong", "[? if spd_prussia = 2 : 是 ?] 强大", "E03"),
        ("conditional unclosed", "body", "[? if a : x ?] y", "[? if a : x 是", "E03"),
        ("scene ref changed", "choice", "Go to @root now", "现在前往 @roott", "E05"),
        ("code block edited", "body", "A {! Q.x = 1; !} B", "甲 {! Q.x = 2; !} 乙", "E04"),
        ("html attribute edited", "body", '{!<span class="tooltip-text" title="Social Democratic Party">SPD</span>!}',
         '{!<span class="tip-text" title="德国社会民主党">SPD</span>!}', "E04"),
        ("html table tag broken", "body", '{!<tr><td>Party</td><td>Vote share</td><td>% Change</td></tr>!}',
         '{!<tr><td>政党</td><td>得票率</td></tr>!}', "E04"),
        ("html button id altered", "body", '{!<input type="text" size="25" id="mod_url" name="mod_url"/> <button id="submit">Submit</button>!}',
         '{!<input type="text" size="25" id="mod_url" name="mod_url"/> <button id="go">提交</button>!}', "E04"),
        ("control char", "title", "Title", "标题\x07", "E01"),
        ("untranslated copy", "title", "The Great Depression begins", "The Great Depression begins", "E08"),
        ("emphasis markers lost", "body", "This is **very** important.", "这非常重要。", "E07"),
    ]
    good = [
        ("legal reorder + translation", "body", "[? if a : Hello ?] [+ name +], welcome.", "[? if a : 你好 ?]，[+ name +]，欢迎。"),
        ("html title translated", "body", '{!<span class="tooltip-text" title="Social Democratic Party">SPD</span>!}: [+ spd_r +]%',
         '{!<span class="tooltip-text" title="德国社会民主党">SPD</span>!}：[+ spd_r +]%'),
        ("html table headers translated", "body", '{!<tr><td>Party</td><td>Vote share</td><td>% Change</td></tr>!}',
         '{!<tr><td>政党</td><td>得票率</td><td>变化</td></tr>!}'),
        ("html button label translated", "body", '{!<input type="text" size="25" id="mod_url" name="mod_url"/> <button id="submit">Submit</button>!}',
         '{!<input type="text" size="25" id="mod_url" name="mod_url"/> <button id="submit">提交</button>!}'),
    ]
    ok = True
    for name, etype, src, tgt, code in cases:
        errs, _ = validate_pair({"type": etype, "scene_id": "t"}, src, tgt, allow, False)
        hit = any(e.startswith(code) for e in errs)
        print(f"  {'ok ' if hit else 'FAIL'} detects {code}: {name}")
        ok &= hit
    for name, etype, src, tgt in good:
        errs, _ = validate_pair({"type": etype, "scene_id": "t"}, src, tgt, allow, False)
        print(f"  {'ok ' if not errs else 'FAIL'} accepts valid: {name} {errs if errs else ''}")
        ok &= not errs
    return ok


def gate_incremental_merge() -> bool:
    """Simulate `git pull`: unchanged / changed / moved / new / removed entries."""
    from extract import merge_entries
    from dendry_parser import sha256_short

    def ent(i, src, tgt="", status="new", file="f"):
        return {"id": f"{file}::s::body::{i}", "file": file, "scene_id": "s", "type": "body", "source": src,
                "source_hash": sha256_short(src), "target": tgt, "status": status}

    old = [ent(0, "Keep me", "保持", "translated"), ent(1, "Old wording", "旧译文", "reviewed"),
           ent(2, "Move me", "移动", "translated"), ent(3, "Delete me", "删除", "translated")]
    # upstream: slot 1 reworded, a NEW line inserted at slot 2 (so 'Move me' shifts to slot 3), 'Delete me' gone
    fresh = [ent(0, "Keep me"), ent(1, "New wording"), ent(2, "Brand new line"), ent(3, "Move me")]
    res_list = merge_entries(fresh, old)
    m = {e["id"]: e for e in res_list if e.get("status") != "obsolete"}
    checks = [
        ("unchanged keeps target+status", m["f::s::body::0"]["target"] == "保持" and m["f::s::body::0"]["status"] == "translated"),
        ("changed source -> fuzzy, old target kept, prev_source stored",
         m["f::s::body::1"]["status"] == "fuzzy" and m["f::s::body::1"]["target"] == "旧译文"
         and m["f::s::body::1"]["prev_source"] == "Old wording"),
        ("new line -> status new, empty target", m["f::s::body::2"]["status"] == "new" and m["f::s::body::2"]["target"] == ""),
        ("shifted line follows its text (hash match)", m["f::s::body::3"]["target"] == "移动"),
        ("vanished translated line kept as obsolete", any(e["status"] == "obsolete" and e["target"] == "删除" for e in res_list)),
    ]
    ok = True
    for name, res in checks:
        print(f"  {'ok ' if res else 'FAIL'} {name}")
        ok &= res
    return ok


def gate_compile() -> bool:
    base = BUILD_DIR / "baseline"
    rt = BUILD_DIR / "roundtrip"
    materialize_source(base / "source", None)  # verbatim copy of the English source
    for proj in (base, rt):
        if run_npm_compile(proj) != 0:
            print(f"  dendrynexus FAILED for {proj}")
            return False
    a, b = base / "out" / "game.json", rt / "out" / "game.json"
    if not a.exists() or not b.exists():
        print("  game.json missing"); return False
    # dendrynexus reads files asynchronously, so object key order in game.json is not deterministic.
    # Compare the canonical JSON (sorted keys, project dir stripped) -> semantic identity.
    import json
    import re

    def canon(p, proj):
        txt = p.read_text(encoding="utf-8")
        doc = json.loads(txt)
        s = json.dumps(doc, sort_keys=True, ensure_ascii=False)
        s = s.replace(str(proj).replace("\\", "/"), "<PROJ>").replace(json.dumps(str(proj))[1:-1], "<PROJ>")
        return s

    ca, cb = canon(a, base), canon(b, rt)
    same = ca == cb
    print(f"  baseline game.json {a.stat().st_size} bytes, roundtrip game.json {b.stat().st_size} bytes -> "
          f"{'CANONICAL-JSON IDENTICAL (same scenes, text, logic)' if same else 'DIFFERENT'}")
    if not same:
        ja, jb = json.loads(ca), json.loads(cb)
        for k in ja:
            if ja[k] != jb.get(k):
                print("  first differing top-level key:", k)
                break
    return same


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-compile", action="store_true")
    args = ap.parse_args()
    results = {}
    step(1, "parser identity (parse -> reconstruct)")
    results["parser identity"] = gate_parser()
    step(2, "fill target := source, write to .build_zh/roundtrip/source, compare with source/")
    results["file-by-file identity"] = gate_fill_and_compare()
    step(3, "validate.py --identity")
    results["validate --identity"] = run_validate(["--identity"]) == 0
    step(4, "validator self-test (must catch deliberate corruption)")
    results["validator self-test"] = gate_validator_selftest()
    step(4.5, "incremental merge (git pull simulation)")
    results["incremental merge"] = gate_incremental_merge()
    if not args.skip_compile:
        step(5, "dendrynexus compile: baseline vs round-trip")
        results["dendrynexus compile identical"] = gate_compile()
    print("\n=== SUMMARY")
    for k, v in results.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
