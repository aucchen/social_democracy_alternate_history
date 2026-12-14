#!/usr/bin/env python3
"""
chunks.py - Export untranslated scenes into web-LLM-friendly chunks and safely import translations back.

Directory layout (under tools/i18n/chunks/):
  PROMPT_TEMPLATE.md   Copy-paste prompt for Gemini Web UI (includes locked glossary & syntax rules)
  manifest.json        Index of all chunks with file coverage, entry counts, and word counts
  todo/*.json          Clean minimal JSON chunks (~1,800-2,400 words each) ready to copy-paste
  done/                Drop Gemini's JSON output here (even raw markdown ```json ... ``` blocks work!)

Usage:
  python tools/i18n/chunks.py export [--max-words 2200] [--max-entries 110]
  python tools/i18n/chunks.py import [path_or_dir] [--allow-partial] [--force-overwrite]
  python tools/i18n/chunks.py status
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

from common import I18N_DIR, SCENES_JSON, load_json, save_json
from validate import load_allowlist, validate_pair

CHUNKS_DIR = I18N_DIR / "chunks"
TODO_DIR = CHUNKS_DIR / "todo"
DONE_DIR = CHUNKS_DIR / "done"
MANIFEST_PATH = CHUNKS_DIR / "manifest.json"
PROMPT_PATH = CHUNKS_DIR / "PROMPT_TEMPLATE.md"
GLOSSARY_PATH = I18N_DIR / "glossary.json"


def _word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z]+", text))


def _module_of(rel_file: str) -> str:
    if rel_file == "source/scenes/credits.scene.dry":
        return "06_credits"
    parts = rel_file.split("/")
    if len(parts) <= 3:
        return "01_misc"
    sub = parts[2]
    return {
        "advisors": "02_advisors",
        "party_affairs": "03_party_affairs",
        "government_affairs": "04_government_affairs",
        "events": "05_events",
    }.get(sub, f"99_{sub}")


def _to_chunk_item(entry: dict) -> dict:
    item = {
        "id": entry["id"],
        "scene_id": entry["scene_id"],
        "type": entry["type"],
        "source": entry["source"],
        "target": entry.get("target") or "",
    }
    if entry.get("status") == "fuzzy" and entry.get("prev_source"):
        item["prev_source"] = entry["prev_source"]
    return item


def _pack_units(units: List[Tuple[str, List[dict]]], max_words: int, max_entries: int) -> List[List[dict]]:
    """Pack (label, entries) units sequentially without splitting a unit unless it alone exceeds limits."""
    batches: List[List[dict]] = []
    cur: List[dict] = []
    cur_words = 0

    for _, entries in units:
        u_words = sum(_word_count(e["source"]) for e in entries)
        u_len = len(entries)
        if cur and (cur_words + u_words > max_words or len(cur) + u_len > max_entries):
            batches.append(cur)
            cur = []
            cur_words = 0
        cur.extend(entries)
        cur_words += u_words
    if cur:
        batches.append(cur)
    return batches


def _split_large_file(entries: List[dict], max_words: int, max_entries: int) -> List[List[dict]]:
    """Split a large file along scene_id boundaries."""
    by_scene: List[Tuple[str, List[dict]]] = []
    cur_sid = None
    cur_list: List[dict] = []
    for e in entries:
        if e["scene_id"] != cur_sid:
            if cur_list:
                by_scene.append((cur_sid or "", cur_list))
            cur_sid = e["scene_id"]
            cur_list = [e]
        else:
            cur_list.append(e)
    if cur_list:
        by_scene.append((cur_sid or "", cur_list))

    # If any single subscene still exceeds 1.5x limit, split that subscene cleanly by entry count
    refined: List[Tuple[str, List[dict]]] = []
    for sid, es in by_scene:
        w = sum(_word_count(x["source"]) for x in es)
        if len(es) > max_entries * 1.4 or w > max_words * 1.4:
            sub_cur: List[dict] = []
            sub_w = 0
            part = 1
            for x in es:
                xw = _word_count(x["source"])
                if sub_cur and (sub_w + xw > max_words or len(sub_cur) + 1 > max_entries):
                    refined.append((f"{sid}#{part}", sub_cur))
                    part += 1
                    sub_cur = []
                    sub_w = 0
                sub_cur.append(x)
                sub_w += xw
            if sub_cur:
                refined.append((f"{sid}#{part}", sub_cur))
        else:
            refined.append((sid, es))
    return _pack_units(refined, max_words, max_entries)


def build_prompt_template() -> str:
    glossary = load_json(GLOSSARY_PATH, {})
    acronyms = glossary.get("acronyms", {})
    orgs = glossary.get("organizations_and_institutions", {})
    factions = glossary.get("factions_and_terms", {})
    pubs = glossary.get("publications", {})
    persons = glossary.get("persons", {})

    def fmt_dict(d: dict, val_fn=lambda v: v) -> str:
        return "、".join(f"`{k}`→{val_fn(v)}" for k, v in d.items())

    party_str = "、".join(
        f"`{k}`→{v['short']}" + (f"（全称：{v['full']}）" if v["full"] != v["short"] else "")
        for k, v in acronyms.items()
    )

    return f"""# Gemini 网页端协同翻译提示词模板（《社会民主主义：架空历史》zh-CN）

每次开新对话或发送分片时，**先复制下面整段提示词，再紧接着粘贴某个 `todo/*.json` 文件的内容**即可。
拿到 Gemini 输出的 JSON 代码块后，将其保存为 `tools/i18n/chunks/done/<同名>.json`（保留 ````json` 标记也没关系），随后运行 `python tools/i18n/chunks.py import` 即可自动校验并合入主库。

---

## 请复制以下提示词发送给 Gemini：

````text
你现在是历史策略文字游戏《Social Democracy: An Alternate History》（魏玛德国社民党历史模拟，1928–1933）的专业简体中文（zh-CN）本地化译者。请将下面 JSON 数组中的每一条 `source` 字段翻译为信达雅、符合现代汉语史学出版规范的简体中文，填入对应条目的 `target` 字段，并原样输出合法的 JSON 数组（只输出一个 ```json 代码块，不要删减条目、不要改动 `id`、`scene_id`、`type`、`source` 字段）。

### 严格语法防呆规则（违反会导致构建校验失败）：
1. 必须原样保留所有动态插值 `[+ ... +]`（如 `[+ chancellor +]`、`[+ spd_r +]`、`[+ month : month +]`），不得翻译、删改或增减其中任何变量名与冒号格式，但可根据中文语序移动其位置。
2. 必须原样保留所有行内条件块 `[? cond : text ?]` 中的条件表达式（`[? ... :` 部分一个字符都不能改）与闭合符 `?]`，只翻译冒号 `:` 与 `?]` 之间的自然语言文本；数量必须与原文完全一致。
3. 必须原样保留所有 `@scene_id` 跳转标记、Markdown 强调标记（`*斜体*`、`**粗体**` 的成对数量必须与原文一致）。
4. 对 `{{! ... !}}` 内嵌代码/HTML 块：
   - 若块内是 JS 代码或纯结构标签（如 `{{!<br><br>!}}`、`{{!<table>!}}`），必须原样不动；
   - 若块内是 `<span class="tooltip-text" title="英文全称">英文简称</span>` 或 `<td>英文</td>` / `<button ...>英文</button>`，**严禁改动标签名、`class`、`id`、`style` 等非文本属性**，仅翻译 `title="..."` 内的悬停文本与标签之间的可见文本。
5. 每条 `target` 必须是单行字符串（禁止换行符 `\\n`），标点使用中文全角标点（如 `，。：；“”——`），中文与数字/英文缩写之间按常规自然衔接即可。

### 锁定术语表（必须严格统一）：
- 政党与组织简称（正文与侧栏统一用中文简称；悬停 tooltip `title` 中用全称）：{party_str}
- 重要机构与组织：{fmt_dict(orgs)}
- 党内派系与政治/经济术语（注意 `centrist` 译“中派”，`Center Party` 译“中央党”；社民党路线转型语境下 `People's Party` 严格译“全民政党”，`SAPD` 不使用“社工党”）：{fmt_dict(factions)}
- 报刊与著作：{fmt_dict(pubs)}
- 核心历史人物：{fmt_dict(persons)}

请现在翻译以下 JSON 分片：
````
"""


def cmd_export(args) -> int:
    doc = load_json(SCENES_JSON, {"entries": []})
    entries = doc["entries"]

    by_mod_file: Dict[str, Dict[str, List[dict]]] = defaultdict(lambda: defaultdict(list))
    for e in entries:
        if e.get("status") == "obsolete":
            continue
        tgt = (e.get("target") or "").strip()
        is_fuzzy = e.get("status") == "fuzzy"
        if tgt and not (args.include_fuzzy and is_fuzzy):
            continue
        mod = _module_of(e["file"])
        by_mod_file[mod][e["file"]].append(e)

    if TODO_DIR.exists():
        for old_f in TODO_DIR.glob("*.json"):
            old_f.unlink()
    TODO_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)

    manifest_chunks = []
    chunk_idx = 0

    for mod in sorted(by_mod_file):
        files_map = by_mod_file[mod]
        small_units: List[Tuple[str, List[dict]]] = []
        large_batches: List[Tuple[str, List[dict]]] = []

        for f in sorted(files_map):
            es = files_map[f]
            w = sum(_word_count(e["source"]) for e in es)
            if w > args.max_words or len(es) > args.max_entries:
                parts = _split_large_file(es, args.max_words, args.max_entries)
                for p_i, part_es in enumerate(parts, 1):
                    short_name = Path(f).name.replace(".scene.dry", "")
                    large_batches.append((f"{short_name}_p{p_i}", part_es))
            else:
                small_units.append((f, es))

        packed = _pack_units(small_units, args.max_words, args.max_entries)
        all_batches: List[Tuple[str, List[dict]]] = []
        for idx_p, batch in enumerate(packed, 1):
            all_batches.append((f"pack{idx_p:02d}", batch))
        all_batches.extend(large_batches)

        for label, batch in all_batches:
            chunk_idx += 1
            fname = f"{chunk_idx:02d}_{mod}_{label}.json"
            payload = [_to_chunk_item(e) for e in batch]
            out_file = TODO_DIR / fname
            save_json(out_file, payload)
            words = sum(_word_count(e["source"]) for e in batch)
            files_covered = sorted({e["file"].replace("source/scenes/", "") for e in batch})
            manifest_chunks.append(
                {
                    "chunk": fname,
                    "module": mod,
                    "entries": len(payload),
                    "words": words,
                    "size_kb": round(out_file.stat().st_size / 1024, 1),
                    "files": files_covered,
                }
            )

    save_json(
        MANIFEST_PATH,
        {
            "total_chunks": len(manifest_chunks),
            "total_entries": sum(c["entries"] for c in manifest_chunks),
            "total_words": sum(c["words"] for c in manifest_chunks),
            "limits": {"max_words": args.max_words, "max_entries": args.max_entries},
            "chunks": manifest_chunks,
        },
    )
    PROMPT_PATH.write_text(build_prompt_template(), encoding="utf-8")
    print(f"Exported {len(manifest_chunks)} chunks ({sum(c['entries'] for c in manifest_chunks)} entries, "
          f"{sum(c['words'] for c in manifest_chunks)} words) into {TODO_DIR}")
    print(f"Prompt template: {PROMPT_PATH}")
    print(f"Manifest:        {MANIFEST_PATH}")
    return 0


def _parse_llm_json(raw_text: str) -> List[dict]:
    """Parse either pure JSON array or a Markdown response containing a ```json ... ``` block."""
    s = raw_text.strip()
    if s.startswith("\ufeff"):
        s = s[1:]
    # Try direct JSON first
    try:
        data = json.loads(s)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return data["entries"]
    except json.JSONDecodeError:
        pass
    # Extract fenced code block
    m = re.search(r"```(?:json)?\s*\n(.*?)\n```", s, re.S)
    if m:
        data = json.loads(m.group(1).strip())
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return data["entries"]
    raise ValueError("Could not find a valid JSON array (or ```json fenced block)")


def cmd_import(args) -> int:
    target_path = Path(args.path) if args.path else DONE_DIR
    if target_path.is_dir():
        files = sorted(list(target_path.glob("*.json")) + list(target_path.glob("*.txt")) + list(target_path.glob("*.md")))
    elif target_path.is_file():
        files = [target_path]
    else:
        print(f"Path not found: {target_path}", file=sys.stderr)
        return 1

    if not files:
        print(f"No chunk files found in {target_path}")
        return 0

    doc = load_json(SCENES_JSON, {"entries": []})
    by_id: Dict[str, dict] = {e["id"]: e for e in doc["entries"] if e.get("status") != "obsolete"}
    allow = load_allowlist()

    total_imported = 0
    total_skipped = 0
    errors: List[str] = []
    warnings: List[str] = []
    pending_updates: List[Tuple[dict, str]] = []

    for f in files:
        try:
            items = _parse_llm_json(f.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"[{f.name}] JSON parse error: {exc}")
            continue

        for item in items:
            if not isinstance(item, dict) or "id" not in item:
                errors.append(f"[{f.name}] malformed item without 'id': {str(item)[:80]}")
                continue
            eid = item["id"]
            master = by_id.get(eid)
            if master is None:
                errors.append(f"[{f.name}] unknown id (not in scenes.json): {eid}")
                continue
            if "source" in item and item["source"] != master["source"]:
                errors.append(f"[{f.name}] source mismatch on {eid} (upstream changed?)")
                continue
            tgt = (item.get("target") or "").strip()
            if not tgt:
                if not args.allow_partial:
                    errors.append(f"[{f.name}] empty target for {eid}")
                else:
                    total_skipped += 1
                continue
            if (master.get("target") or "").strip() and not args.force_overwrite and master.get("status") != "fuzzy":
                if master["target"] == tgt:
                    continue
            errs, warns = validate_pair(
                master, master["source"], tgt, allow, identity=(item.get("status") == "keep")
            )
            if errs:
                for er in errs:
                    errors.append(f"[{f.name}] {eid}: {er}")
                continue
            for w in warns:
                warnings.append(f"[{f.name}] {eid}: {w}")
            pending_updates.append((master, tgt, "keep" if item.get("status") == "keep" else "translated"))

    if errors:
        print(f"IMPORT ABORTED: {len(errors)} error(s) found (scenes.json was NOT modified):")
        for er in errors[:40]:
            print(" ", er)
        if len(errors) > 40:
            print(f"  ... and {len(errors) - 40} more")
        return 1

    for master, tgt, st in pending_updates:
        master["target"] = tgt
        master["status"] = st
        master.pop("prev_source", None)
        total_imported += 1

    if total_imported:
        save_json(SCENES_JSON, doc)

    for w in warnings[:20]:
        print("warn ", w)
    print(f"Imported {total_imported} entries from {len(files)} file(s) "
          f"(skipped_empty={total_skipped}, warnings={len(warnings)}).")
    return 0


def cmd_status(_args) -> int:
    doc = load_json(SCENES_JSON, {"entries": []})
    active = [e for e in doc["entries"] if e.get("status") != "obsolete"]
    done = sum(1 for e in active if (e.get("target") or "").strip())
    fuzzy = sum(1 for e in active if e.get("status") == "fuzzy")
    print(f"scenes.json: {done}/{len(active)} translated ({done/len(active)*100:.1f}%), fuzzy={fuzzy}, remaining={len(active)-done}")
    if MANIFEST_PATH.exists():
        man = load_json(MANIFEST_PATH, {})
        done_files = {p.name for p in DONE_DIR.glob("*.json")} if DONE_DIR.exists() else set()
        print(f"chunks: {len(done_files)} in done/ vs {man.get('total_chunks', 0)} exported in todo/")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export", help="export untranslated entries to web-friendly JSON chunks")
    p_exp.add_argument("--max-words", type=int, default=2200)
    p_exp.add_argument("--max-entries", type=int, default=110)
    p_exp.add_argument("--include-fuzzy", action="store_true")

    p_imp = sub.add_parser("import", help="validate and merge translated chunk(s) into scenes.json")
    p_imp.add_argument("path", nargs="?", help="file or directory (default: tools/i18n/chunks/done)")
    p_imp.add_argument("--allow-partial", action="store_true", help="skip empty targets instead of erroring")
    p_imp.add_argument("--force-overwrite", action="store_true", help="overwrite already-translated entries")

    sub.add_parser("status", help="show translation and chunk progress")

    args = ap.parse_args()
    if args.cmd == "export":
        return cmd_export(args)
    if args.cmd == "import":
        return cmd_import(args)
    return cmd_status(args)


if __name__ == "__main__":
    sys.path.insert(0, str(I18N_DIR))
    raise SystemExit(main())
