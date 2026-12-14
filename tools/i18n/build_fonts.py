#!/usr/bin/env python3
"""
build_fonts.py - subset open-source CJK fonts (Noto Serif SC + Zhuque Fangsong) to only
the glyphs used in the zh-CN build, outputting compact .woff2 files into out/html/fonts/.

Licenses:
  * Noto Serif SC (SIL Open Font License 1.1)
  * Zhuque Fangsong (SIL Open Font License 1.1)

Full TTFs are cached under .build_zh/fonts_cache/ (gitignored) so re-subsetting after
future translation updates takes only a few seconds.

Usage:
  python tools/i18n/build_fonts.py
"""

from __future__ import annotations

import io
import pathlib
import sys
import urllib.request
import zipfile

from fontTools import subset

from common import BUILD_DIR, I18N_DIR, OUT_HTML_DIR

CACHE_DIR = BUILD_DIR / "fonts_cache"
FONTS_OUT = OUT_HTML_DIR / "fonts"

SOURCES = [
    (
        "NotoSerifSC-Subset.woff2",
        "NotoSerifSC[wght].ttf",
        "https://raw.githubusercontent.com/google/fonts/main/ofl/notoserifsc/NotoSerifSC%5Bwght%5D.ttf",
    ),
    (
        "ZhuqueFangsong-Subset.woff2",
        "ZhuqueFangsong-Regular.ttf",
        "https://github.com/TrionesType/zhuque/releases/download/v0.212/ZhuqueFangsong-v0.212.zip",
    ),
]

# Always keep standard ASCII + common Chinese punctuation + UI/date digits even if absent
EXTRA_CHARS = (
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    " !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "，。、；：？！“”‘’（）《》【】—…·～℃％‰°"
    "年月日时分秒上下左右中开关读写删导选关闭确定取消"
    "ÄÖÜäöüßéèêàáâîïôûç"
)


def collect_corpus_chars() -> str:
    chars = set(EXTRA_CHARS)
    for rel in ("game-zh.json", "i18n_zh.js", "index.html", "game.css"):
        p = OUT_HTML_DIR / rel
        if p.exists():
            chars.update(p.read_text(encoding="utf-8"))
    # Drop control chars
    return "".join(sorted(c for c in chars if ord(c) >= 0x20))


def ensure_downloaded(filename: str, url: str) -> pathlib.Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = CACHE_DIR / filename
    if dest.exists() and dest.stat().st_size > 100_000:
        return dest
    print(f"Downloading {filename} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    if url.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            dest.write_bytes(zf.read(filename))
    else:
        dest.write_bytes(data)
    print(f"  saved {dest} ({dest.stat().st_size / 1024 / 1024:.1f} MB)")
    return dest


def build_subset(ttf_path: pathlib.Path, out_woff2: pathlib.Path, text: str) -> None:
    FONTS_OUT.mkdir(parents=True, exist_ok=True)
    args = [
        str(ttf_path),
        f"--text={text}",
        "--flavor=woff2",
        f"--output-file={out_woff2}",
        "--layout-features=*",
        "--no-hinting",
        "--desubroutinize",
    ]
    subset.main(args)


def main() -> int:
    text = collect_corpus_chars()
    print(f"Collected {len(text)} unique characters from zh-CN build.")
    for out_name, cache_name, url in SOURCES:
        ttf = ensure_downloaded(cache_name, url)
        out_path = FONTS_OUT / out_name
        print(f"Subsetting -> {out_path.relative_to(OUT_HTML_DIR.parent.parent)} ...")
        build_subset(ttf, out_path, text)
        print(f"  done: {out_path.stat().st_size / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(I18N_DIR))
    raise SystemExit(main())
