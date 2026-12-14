#!/usr/bin/env python3
"""Shared paths and helpers for the zh-CN localization toolchain."""

from __future__ import annotations

import json
import pathlib
from typing import Dict, Iterator, List, Tuple

from dendry_parser import (
    Segment,
    make_entry_id,
    parse_qdisplay_file,
    parse_scene_file,
    sha256_short,
)

LANG = "zh-CN"
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE_DIR = REPO_ROOT / "source"
OUT_HTML_DIR = REPO_ROOT / "out" / "html"
I18N_DIR = REPO_ROOT / "tools" / "i18n"
DATA_DIR = I18N_DIR / "data" / LANG
BUILD_DIR = REPO_ROOT / ".build_zh"

SCENES_JSON = DATA_DIR / "scenes.json"
QDISPLAYS_JSON = DATA_DIR / "qdisplays.json"
UI_JSON = DATA_DIR / "ui.json"
DYNAMIC_JSON = DATA_DIR / "dynamic_strings.json"
GLOSSARY_DRAFT = I18N_DIR / "glossary_draft.json"
GLOSSARY_LOCKED = I18N_DIR / "glossary.json"


def rel_posix(path: pathlib.Path, base: pathlib.Path = REPO_ROOT) -> str:
    return path.relative_to(base).as_posix()


def read_text_lf(path: pathlib.Path) -> str:
    """Read as UTF-8 without newline translation (keeps \\r\\n if present)."""
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def write_text_lf(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def iter_scene_files() -> Iterator[pathlib.Path]:
    yield from sorted(SOURCE_DIR.rglob("*.scene.dry"), key=lambda p: p.as_posix())


def iter_qdisplay_files() -> Iterator[pathlib.Path]:
    yield from sorted(SOURCE_DIR.rglob("*.qdisplay.dry"), key=lambda p: p.as_posix())


def default_scene_id(path: pathlib.Path) -> str:
    """Dendry scene id of a file = file name without '.scene.dry'."""
    name = path.name
    for suffix in (".scene.dry", ".qdisplay.dry", ".dry"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def parse_source_file(path: pathlib.Path) -> Tuple[str, List[Segment]]:
    """Return (rel_file, segments) for any translatable .dry file under source/."""
    text = read_text_lf(path)
    rel = rel_posix(path)
    sid = default_scene_id(path)
    if path.name.endswith(".qdisplay.dry"):
        return rel, parse_qdisplay_file(text, sid)
    return rel, parse_scene_file(text, sid)


def build_entries_for_file(path: pathlib.Path) -> List[dict]:
    rel, segs = parse_source_file(path)
    entries: List[dict] = []
    for seg in segs:
        if seg.kind != "translatable":
            continue
        entries.append(
            {
                "id": make_entry_id(rel, seg.scene_id, seg.entry_type, seg.index),
                "file": rel,
                "scene_id": seg.scene_id,
                "type": seg.entry_type,
                "line": seg.line_no,
                "source": seg.text,
                "source_hash": sha256_short(seg.text),
                "target": "",
                "status": "new",
            }
        )
    return entries


def load_json(path: pathlib.Path, default):
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_entries(path: pathlib.Path) -> List[dict]:
    data = load_json(path, {"entries": []})
    return data["entries"] if isinstance(data, dict) else data


def effective_target(entry: dict) -> str:
    """Target used for build; empty when untranslated."""
    return entry.get("target", "") or ""
