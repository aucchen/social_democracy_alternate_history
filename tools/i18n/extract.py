#!/usr/bin/env python3
"""
extract.py - extract translatable text from source/ into structured JSON.

Outputs (under tools/i18n/data/zh-CN/):
  scenes.json    - .scene.dry entries (title/subtitle/unavailable_subtitle/choice/body/html_option)
  qdisplays.json - .qdisplay.dry range labels
  ui.json        - front-end UI strings (index.html / game.js / d3-linegraph.js / library chart legends)
  (dynamic_strings.json is produced by extract_dynamic.py)

Incremental behaviour (safe for `git pull`):
  * source unchanged           -> keep target, status stays as it was (translated/reviewed/...)
  * source changed             -> keep old target, status="fuzzy", prev_source stored
  * entry only moved in a file -> matched by (file, source_hash); target kept
  * brand-new entry            -> status="new", target=""
  * entry vanished upstream    -> status="obsolete" (kept so work isn't lost, ignored by build)

Usage:
  python tools/i18n/extract.py            # (re)generate all JSON, merging with existing targets
  python tools/i18n/extract.py --check    # report what would change, write nothing
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from typing import Dict, List

from common import (
    I18N_DIR,
    QDISPLAYS_JSON,
    SCENES_JSON,
    UI_JSON,
    build_entries_for_file,
    iter_qdisplay_files,
    iter_scene_files,
    load_json,
    save_json,
)
from ui_catalog import build_ui_entries

PRESERVED_STATUSES = {"translated", "reviewed", "fuzzy"}


def merge_entries(fresh: List[dict], old: List[dict]) -> List[dict]:
    """
    Merge freshly extracted entries with existing ones, preserving targets.
    Uses 3-pass matching so shifted/moved entries are matched by (file, source_hash)
    before falling back to slot-based fuzzy matching:
      Pass 1: exact id + exact source_hash
      Pass 2: exact (file, source_hash) for moved/shifted entries
      Pass 3: same id with changed source_hash -> fuzzy (keeps old target + prev_source)
    """
    old_by_id: Dict[str, dict] = {e["id"]: e for e in old if e.get("status") != "obsolete"}
    pool: Dict[tuple, List[dict]] = defaultdict(list)
    for e in old:
        if e.get("status") != "obsolete" and e.get("target"):
            pool[(e["file"], e["source_hash"])].append(e)

    merged: List[dict] = [dict(e) for e in fresh]
    matched_fresh: set[int] = set()
    claimed_old_ids: set[str] = set()

    # Pass 1: exact id + exact source_hash
    for i, e in enumerate(merged):
        prev = old_by_id.get(e["id"])
        if prev is not None and prev["source_hash"] == e["source_hash"]:
            e["target"] = prev.get("target", "")
            e["status"] = prev.get("status", "new") if e["target"] else "new"
            if prev.get("note"):
                e["note"] = prev["note"]
            matched_fresh.add(i)
            claimed_old_ids.add(prev["id"])

    # Pass 2: exact (file, source_hash) for shifted/moved entries
    for i, e in enumerate(merged):
        if i in matched_fresh:
            continue
        for cand in pool.get((e["file"], e["source_hash"]), []):
            if cand["id"] not in claimed_old_ids:
                e["target"] = cand["target"]
                e["status"] = cand.get("status", "translated")
                if cand.get("note"):
                    e["note"] = cand["note"]
                matched_fresh.add(i)
                claimed_old_ids.add(cand["id"])
                break

    # Pass 3: same id, source changed upstream -> fuzzy
    for i, e in enumerate(merged):
        if i in matched_fresh:
            continue
        prev = old_by_id.get(e["id"])
        if prev is not None and prev["id"] not in claimed_old_ids:
            if prev.get("target"):
                e["target"] = prev["target"]
                e["status"] = "fuzzy"
                e["prev_source"] = prev["source"]
                if prev.get("note"):
                    e["note"] = prev["note"]
            claimed_old_ids.add(prev["id"])
            matched_fresh.add(i)

    # Pass 4: keep translated-but-vanished entries as obsolete (never silently drop work)
    for e in old:
        if e["id"] in claimed_old_ids:
            continue
        if e.get("status") == "obsolete" or e.get("target"):
            obs = dict(e)
            obs["status"] = "obsolete"
            merged.append(obs)
    return merged


def summarize(entries: List[dict]) -> Counter:
    return Counter(e.get("status", "new") for e in entries)


def extract_group(name: str, files, out_path, check_only: bool) -> List[dict]:
    fresh: List[dict] = []
    for path in files:
        fresh.extend(build_entries_for_file(path))
    old_doc = load_json(out_path, {"entries": []})
    old = old_doc["entries"] if isinstance(old_doc, dict) else old_doc
    merged = merge_entries(fresh, old)
    stats = summarize(merged)
    types = Counter(e["type"] for e in merged if e.get("status") != "obsolete")
    print(f"[{name}] {len([e for e in merged if e.get('status') != 'obsolete'])} entries "
          f"from {len(set(e['file'] for e in fresh))} files | status={dict(stats)} | types={dict(types)}")
    if not check_only:
        save_json(out_path, {"language": "zh-CN", "kind": name, "entries": merged})
    return merged


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="dry run: do not write JSON")
    args = ap.parse_args()

    extract_group("scenes", iter_scene_files(), SCENES_JSON, args.check)
    extract_group("qdisplays", iter_qdisplay_files(), QDISPLAYS_JSON, args.check)

    # UI entries: catalog is the source of truth for English UI strings
    ui_fresh = build_ui_entries()
    old_doc = load_json(UI_JSON, {"entries": []})
    old = old_doc["entries"] if isinstance(old_doc, dict) else old_doc
    ui_merged = merge_entries(ui_fresh, old)
    print(f"[ui] {len(ui_fresh)} entries | status={dict(summarize(ui_merged))}")
    if not args.check:
        save_json(UI_JSON, {"language": "zh-CN", "kind": "ui", "entries": ui_merged})
        print(f"Wrote JSON under {SCENES_JSON.parent}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(I18N_DIR))
    raise SystemExit(main())
