#!/usr/bin/env python3
"""
extract_dynamic.py - audit runtime-assigned English strings that get shown through [+ var +].

These values (names of chancellors/ministers/candidates, party codes, "enemies" phrases,
ideology / curriculum keywords ...) are stored in Dendry qualities and are ALSO used by
view-if / choose-if / [? if ... ?] logic, so they must NEVER be edited in source.

Strategy (display-layer only, logic untouched):
  * Dendry evaluates `[+ var +]` into its own plain string item in the content array and
    hands each item to window.displayText(). In zh-CN mode the injected runtime
    (out/html/i18n_zh.js) maps an item ONLY when the whole item equals a known English
    value (exact match) -> Chinese. Prose around it is untouched and logic still sees
    the original English value.

Outputs:
  data/zh-CN/dynamic_strings.json   one entry per distinct English value (merge-safe)
  tools/i18n/dynamic_strings_report.md   human review checklist

Usage: python tools/i18n/extract_dynamic.py
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from typing import Dict, List, Set

from common import (
    DYNAMIC_JSON,
    I18N_DIR,
    iter_scene_files,
    load_json,
    read_text_lf,
    rel_posix,
    save_json,
    sha256_short,
)
from extract import merge_entries

INTERP_RE = re.compile(r"\[\+\s*([^\]]*?)\s*\+\]")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
STR_RE = re.compile(r"""(['"])((?:\\.|(?!\1).)*)\1""")
RUNTIME_TEXT_RE = re.compile(r"(textContent|innerHTML|innerText|alert\s*\(|\.title\s*=|placeholder)")


def main() -> int:
    texts: Dict[str, str] = {}
    for p in iter_scene_files():
        texts[rel_posix(p)] = read_text_lf(p)

    # 1. variables displayed via plain [+ var +]  (with ': qdisplay' => handled in qdisplays.json)
    shown: Dict[str, Set[str]] = defaultdict(set)
    for f, t in texts.items():
        for m in INTERP_RE.finditer(t):
            expr = m.group(1)
            if ":" in expr:
                continue
            if IDENT_RE.match(expr):
                shown[expr].add(f)
            else:
                shown.setdefault("<expr>", set()).add(f)
    expr_cases = sorted(shown.pop("<expr>", set()))

    # 2. string literals assigned to those variables
    values: Dict[str, Dict[str, Set[str]]] = defaultdict(lambda: defaultdict(set))  # value -> var -> files
    aliases: Dict[str, Set[str]] = defaultdict(set)
    assign_re = re.compile(r"(?<![\w.])(?:Q\.)?([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)\s*([^;\n]*)")
    cond_line_re = re.compile(r"^\s*(view-if|choose-if|unavailable-if)\b|\[\?\s*if\b|\bif\s*\(|\bwhile\s*\(")
    for f, t in texts.items():
        for line in t.splitlines():
            # predicates use a single '=' for comparison -> not an assignment
            if cond_line_re.search(line):
                continue
            for m in assign_re.finditer(line):
                var, rhs = m.group(1), m.group(2)
                if var not in shown:
                    continue
                rhs = re.split(r"\s+(?:and|or)\s+|&&|\|\|", rhs)[0]
                lits = [s.group(2) for s in STR_RE.finditer(rhs)]
                for lit in lits:
                    values[lit][var].add(f)
                if not lits:
                    rhs_s = rhs.strip().rstrip(",")
                    if IDENT_RE.match(rhs_s) and rhs_s != var:
                        aliases[var].add(rhs_s)

    # 2b. object-table lookups assigned to interpolated Q.* vars (e.g. candidate_descs[Q.winner] -> winner_desc)
    obj_assign_re = re.compile(r"var\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{(.*?)\}", re.S)
    lookup_re = re.compile(r"(?:Q\.)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*\[")
    for f, t in texts.items():
        tables = {m.group(1): m.group(2) for m in obj_assign_re.finditer(t)}
        for m in lookup_re.finditer(t):
            var, tbl = m.group(1), m.group(2)
            if var in shown and tbl in tables:
                for sm in STR_RE.finditer(tables[tbl]):
                    values[sm.group(2)][var].add(f)

    # 3. does logic compare the variable with string literals?
    def logic_hits(var: str) -> int:
        n = 0
        pat = re.compile(rf"(?<![\w.])(?:Q\.)?{re.escape(var)}\s*(?:===?|!==?|=|<>)\s*['\"]?\w")
        for t in texts.values():
            for line in t.splitlines():
                s = line.strip()
                if s.startswith(("view-if", "choose-if")) or "[? if" in s or "if (" in s or "if(" in s:
                    n += len(pat.findall(s))
        return n

    var_logic = {v: logic_hits(v) for v in shown}

    entries: List[dict] = []
    for value in sorted(values):
        if not value.strip() or re.fullmatch(r"-?\d+(\.\d+)?", value):
            continue
        vars_ = sorted(values[value])
        files = sorted({f for fs in values[value].values() for f in fs})
        eid = f"dynamic::{value}"
        suggestion = "keep" if re.fullmatch(r"[A-Z]{2,6}", value) else ""
        entries.append(
            {
                "id": eid,
                "file": "dynamic",
                "scene_id": ",".join(vars_),
                "type": "dynamic",
                "source": value,
                "source_hash": sha256_short(value),
                "target": "",
                "status": "new",
                "used_in_logic": any(var_logic.get(v, 0) for v in vars_),
                "suggest": suggestion,
                "files": files,
            }
        )

    old = load_json(DYNAMIC_JSON, {"entries": []})["entries"]
    merged = merge_entries(entries, old)
    # merge_entries rebuilds entries from `fresh`; re-attach extra metadata kept in fresh
    save_json(DYNAMIC_JSON, {"language": "zh-CN", "kind": "dynamic", "entries": merged})

    # 4. other runtime prose written from JS blocks in the .dry files (not extractable as text)
    runtime_hits = []
    for f, t in texts.items():
        for i, line in enumerate(t.splitlines(), 1):
            if RUNTIME_TEXT_RE.search(line) and STR_RE.search(line):
                runtime_hits.append((f, i, line.strip()[:140]))

    # ---- report ----
    out = ["# 动态字符串核查清单（dynamic strings audit）", ""]
    out.append(f"- 全库 `[+ var +]`（不含 `: qdisplay`）纯标识符变量：**{len(shown)}** 个；其中被赋值为英文字符串字面量的变量：**{len({v for d in values.values() for v in d})}** 个。")
    out.append(f"- 去重后需要本地化映射的英文取值：**{len(entries)}** 个（`dynamic_strings.json`）。")
    out.append(f"- 含复杂表达式的 `[+ expr +]`（非单一变量名，需人工确认）出现于 {len(expr_cases)} 个文件。")
    out.append("")
    out.append("## 映射方案")
    out.append("")
    out.append("`[+ var +]` 的值在引擎中作为独立字符串项交给 `window.displayText()`。zh-CN 运行时（`out/html/i18n_zh.js`）仅在**整项文本与下表英文取值完全相等**时替换为译文；逻辑变量值、`view-if`、`[? if … ?]` 判断全部保持英文原值，因此存档与逻辑零影响。")
    out.append("")
    out.append("| 英文取值 | 变量 | 参与逻辑判断 | 建议 | 译文(target) |")
    out.append("|---|---|:--:|---|---|")
    for e in merged:
        if e.get("status") == "obsolete":
            continue
        out.append(
            f"| `{e['source']}` | {e['scene_id']} | {'是' if e.get('used_in_logic') else '否'} | {e.get('suggest') or ''} | {e.get('target') or ''} |"
        )
    out.append("")
    out.append("## 别名赋值（值来自另一个变量，需确认被引用变量的取值已覆盖）")
    out.append("")
    for var in sorted(aliases):
        out.append(f"- `{var}` ← {', '.join('`'+a+'`' for a in sorted(aliases[var]))}")
    out.append("")
    out.append("## 代码块中直接写入 DOM / 弹窗的运行时英文（需前端层处理）")
    out.append("")
    for f, ln, s in runtime_hits[:60]:
        out.append(f"- `{f}:{ln}` `{s}`")
    out.append("")
    (I18N_DIR / "dynamic_strings_report.md").write_text("\n".join(out), encoding="utf-8")
    print(f"dynamic values: {len(entries)}; interpolated vars: {len(shown)}; alias vars: {len(aliases)}; runtime-text hits: {len(runtime_hits)}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(I18N_DIR))
    raise SystemExit(main())
