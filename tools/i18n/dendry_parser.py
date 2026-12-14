#!/usr/bin/env python3
"""
Lossless parser and reconstructor for Dendry .scene.dry and .qdisplay.dry files.

Guarantees that reconstructing a file with target == source reproduces the
exact original text byte-for-byte (LF line endings preserved).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple


TRANSLATABLE_HEADERS = {"title", "subtitle", "unavailable-subtitle"}

HEADER_KV_RE = re.compile(r"^([a-zA-Z0-9_-]+)(\s*:\s*)(.*)$")
CHOICE_LABEL_RE = re.compile(r"^(\s*-\s*@[^:\s]+)(\s*:\s*)(.+)$")
QDISPLAY_LINE_RE = re.compile(r"^(\s*\([^)]*\)\s+)(.+)$")
OPTION_TAG_RE = re.compile(r"(<option\b[^>]*>)([^<]+)(</option>)")

# Regex to strip HTML tags inside {! ... !} to check if there is visible text
HTML_TAG_RE = re.compile(r"<[^>]+>")
HTML_TITLE_ATTR_RE = re.compile(r'\btitle\s*=\s*"([^"]+)"')


@dataclass
class Segment:
    """A contiguous piece of a .dry file."""
    kind: str  # "raw" or "translatable"
    text: str  # exact raw text if kind == "raw"; translatable payload if kind == "translatable"
    scene_id: str = ""
    entry_type: str = ""  # title, subtitle, unavailable_subtitle, choice, body, html_option, qdisplay
    index: int = 0  # occurrence index within (scene_id, entry_type)
    line_no: int = 0


def sha256_short(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _has_translatable_inline_html(line: str) -> bool:
    """Return True if a line consisting only of {! ... !} blocks still contains translatable text or title attrs."""
    # Check title="..." attributes (e.g. tooltip-text)
    if HTML_TITLE_ATTR_RE.search(line):
        return True
    # Strip {! and !} and all HTML tags; check if any alphabetic/word text remains
    inner = line.replace("{!", "").replace("!}", "")
    stripped = HTML_TAG_RE.sub("", inner).strip()
    return bool(re.search(r"[A-Za-z0-9]", stripped))


def _is_pure_structural_html_line(line: str) -> bool:
    """Return True if a body line is purely structural {! ... !} HTML with no visible text."""
    s = line.strip()
    if not s:
        return True
    # Check if removing all {! ... !} leaves nothing
    outside = re.sub(r"\{\!.*?\!\}", "", s).strip()
    if outside:
        return False
    return not _has_translatable_inline_html(s)


def _split_trailing_ws(text: str) -> Tuple[str, str]:
    """Split trailing spaces/tabs so they stay raw and don't pollute translation strings."""
    stripped = text.rstrip(" \t")
    return stripped, text[len(stripped):]


def parse_scene_file(content: str, default_scene_id: str) -> List[Segment]:
    """
    Parse a .scene.dry file into an ordered list of lossless Segments.
    Joining all segments (with translatable text replaced or kept as-is)
    reconstructs the exact original file.
    """
    segments: List[Segment] = []
    # Preserve exact line endings by using splitlines(keepends=True)
    lines = content.splitlines(keepends=True)

    current_scene = default_scene_id
    in_header = True
    in_header_js = False
    in_body_multiline_html = False
    in_options = False          # inside a Dendry options block (col-0 '-' lines)
    last_blank = False          # previous significant line was blank (or header just ended)
    counters: dict[Tuple[str, str], int] = {}

    def next_idx(scene_id: str, entry_type: str) -> int:
        key = (scene_id, entry_type)
        idx = counters.get(key, 0)
        counters[key] = idx + 1
        return idx

    def emit_raw(raw_text: str) -> None:
        if not raw_text:
            return
        if segments and segments[-1].kind == "raw":
            segments[-1].text += raw_text
        else:
            segments.append(Segment(kind="raw", text=raw_text))

    def emit_translatable(payload: str, scene_id: str, entry_type: str, line_no: int) -> None:
        idx = next_idx(scene_id, entry_type)
        segments.append(
            Segment(
                kind="translatable",
                text=payload,
                scene_id=scene_id,
                entry_type=entry_type,
                index=idx,
                line_no=line_no,
            )
        )

    for line_no, raw_line in enumerate(lines, 1):
        # Separate line ending (\n or \r\n or "")
        if raw_line.endswith("\r\n"):
            line, eol = raw_line[:-2], "\r\n"
        elif raw_line.endswith("\n"):
            line, eol = raw_line[:-1], "\n"
        else:
            line, eol = raw_line, ""

        stripped = line.strip()

        # 1. Inside multi-line header JS block ({! ... !})
        if in_header_js:
            emit_raw(raw_line)
            if "!}" in line:
                in_header_js = False
            continue

        # 2. Inside multi-line body HTML block (e.g., <select> in custom_difficulty.scene.dry)
        if in_body_multiline_html:
            # Extract <option ...>Text</option> labels if present on this line
            pos = 0
            found_opt = False
            for m in OPTION_TAG_RE.finditer(line):
                found_opt = True
                emit_raw(line[pos : m.start(2)])
                opt_text = m.group(2)
                if opt_text.strip():
                    emit_translatable(opt_text, current_scene, "html_option", line_no)
                else:
                    emit_raw(opt_text)
                pos = m.end(2)
            if found_opt:
                emit_raw(line[pos:] + eol)
            else:
                emit_raw(raw_line)
            if "!}" in line:
                in_body_multiline_html = False
            continue

        # 3. Subscene marker (@subscene_id) - Dendry only recognises '@' in column 0
        if line[:1] == "@":
            current_scene = stripped[1:].strip()
            in_header = True
            in_options = False
            emit_raw(raw_line)
            continue

        # 4. Header section
        if in_header:
            if stripped == "":
                in_header = False
                last_blank = True
                emit_raw(raw_line)
                continue
            if line[:1] == "#":  # comments: column 0 only
                emit_raw(raw_line)
                continue

            m = HEADER_KV_RE.match(line)
            if m:
                key, sep, val = m.group(1), m.group(2), m.group(3)
                if "{!" in val and "!}" not in val:
                    in_header_js = True
                    emit_raw(raw_line)
                    continue
                if key in TRANSLATABLE_HEADERS and val.strip():
                    payload, trail = _split_trailing_ws(val)
                    emit_raw(key + sep)
                    entry_type = key.replace("-", "_")
                    emit_translatable(payload, current_scene, entry_type, line_no)
                    emit_raw(trail + eol)
                else:
                    emit_raw(raw_line)
                continue
            elif line.startswith((" ", "\t")):
                if "{!" in line and "!}" not in line:
                    in_header_js = True
                emit_raw(raw_line)
                continue
            else:
                # Non-header line encountered immediately without blank line
                in_header = False
                # Fall through to body handling

        # 5. Body section
        if line[:1] == "#":  # comment (column 0 only; an indented '#' is real content)
            emit_raw(raw_line)
            continue
        if stripped == "":
            in_options = False
            last_blank = True
            emit_raw(raw_line)
            continue

        # A col-0 '-' (not '--') right after a blank line starts the options block
        if (not in_options and last_blank and line[:1] == "-" and line[1:2] != "-"):
            in_options = True
        last_blank = False

        # Multi-line {! ... !} starting on a body line (e.g. "Starting dissent: {! <select...")
        if "{!" in line and "!}" not in line:
            in_body_multiline_html = True
            js_start = line.index("{!")
            before_html = line[:js_start]
            html_part = line[js_start:]
            if before_html.strip():
                payload, trail = _split_trailing_ws(before_html)
                emit_translatable(payload, current_scene, "body", line_no)
                emit_raw(trail)
            else:
                emit_raw(before_html)
            # Also check if any <option> tags exist on this opening line
            pos = 0
            found_opt = False
            for m in OPTION_TAG_RE.finditer(html_part):
                found_opt = True
                emit_raw(html_part[pos : m.start(2)])
                opt_text = m.group(2)
                if opt_text.strip():
                    emit_translatable(opt_text, current_scene, "html_option", line_no)
                else:
                    emit_raw(opt_text)
                pos = m.end(2)
            if found_opt:
                emit_raw(html_part[pos:] + eol)
            else:
                emit_raw(html_part + eol)
            continue

        # Choice line (col-0 '-' inside the options block)
        if in_options and line[:1] == "-":
            m_choice = CHOICE_LABEL_RE.match(line)
            if m_choice:
                prefix, sep, label = m_choice.group(1), m_choice.group(2), m_choice.group(3)
                payload, trail = _split_trailing_ws(label)
                emit_raw(prefix + sep)
                emit_translatable(payload, current_scene, "choice", line_no)
                emit_raw(trail + eol)
            else:
                # "- @target" (no label) or "- #tag"
                emit_raw(raw_line)
            continue

        # Pure structural HTML line (e.g. {!<table>!}, {!<svg ...>!})
        if _is_pure_structural_html_line(line):
            emit_raw(raw_line)
            continue

        # Regular body prose line (may include inline [+ ... +], [? ... ?], or inline HTML with text/title)
        # Preserve leading indentation and trailing whitespace
        lead_len = len(line) - len(line.lstrip(" \t"))
        lead = line[:lead_len]
        rest = line[lead_len:]
        payload, trail = _split_trailing_ws(rest)
        if payload:
            emit_raw(lead)
            emit_translatable(payload, current_scene, "body", line_no)
            emit_raw(trail + eol)
        else:
            emit_raw(raw_line)

    return segments


def parse_qdisplay_file(content: str, qdisplay_id: str) -> List[Segment]:
    """Losslessly parse a .qdisplay.dry file."""
    segments: List[Segment] = []
    lines = content.splitlines(keepends=True)
    idx = 0

    def emit_raw(raw_text: str) -> None:
        if not raw_text:
            return
        if segments and segments[-1].kind == "raw":
            segments[-1].text += raw_text
        else:
            segments.append(Segment(kind="raw", text=raw_text))

    for line_no, raw_line in enumerate(lines, 1):
        if raw_line.endswith("\r\n"):
            line, eol = raw_line[:-2], "\r\n"
        elif raw_line.endswith("\n"):
            line, eol = raw_line[:-1], "\n"
        else:
            line, eol = raw_line, ""

        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            emit_raw(raw_line)
            continue

        m = QDISPLAY_LINE_RE.match(line)
        if m:
            prefix, val = m.group(1), m.group(2)
            payload, trail = _split_trailing_ws(val)
            emit_raw(prefix)
            segments.append(
                Segment(
                    kind="translatable",
                    text=payload,
                    scene_id=qdisplay_id,
                    entry_type="qdisplay",
                    index=idx,
                    line_no=line_no,
                )
            )
            idx += 1
            emit_raw(trail + eol)
        else:
            emit_raw(raw_line)

    return segments


def reconstruct(segments: List[Segment], translations: Optional[dict[str, str]] = None, rel_file: str = "") -> str:
    """
    Reconstruct file content from Segments.
    If translations is None, uses seg.text (identity round-trip).
    Otherwise looks up make_entry_id(rel_file, seg.scene_id, seg.entry_type, seg.index).
    """
    out: List[str] = []
    for seg in segments:
        if seg.kind == "raw":
            out.append(seg.text)
        else:
            if translations is None:
                out.append(seg.text)
            else:
                eid = make_entry_id(rel_file, seg.scene_id, seg.entry_type, seg.index)
                target = translations.get(eid, "")
                out.append(target if target else seg.text)
    return "".join(out)


def make_entry_id(rel_file: str, scene_id: str, entry_type: str, index: int) -> str:
    return f"{rel_file}::{scene_id}::{entry_type}::{index}"
