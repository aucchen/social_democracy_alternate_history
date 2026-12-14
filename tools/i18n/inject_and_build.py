#!/usr/bin/env python3
"""
inject_and_build.py - build the zh-CN game from translated JSON (same architecture as v1.5 German).

Pipeline
  1. Run validate.py. ANY error aborts (nothing is written). Use --allow-untranslated for dev builds
     (untranslated entries then fall back to English).
  2. Copy source/ -> .build_zh/source/ (source/ itself is NEVER modified) and write translated text
     back into each .scene.dry / .qdisplay.dry using the lossless segment parser.
  3. Compile with dendrynexus -> out/html/game-zh.json   (game.json stays the English original;
     source/info.dry is copied verbatim, so game.title/author - which form the localStorage keys
     for saves, achievements, settings and language - are identical to the English build)
  4. Generate out/html/i18n_zh.js (UI strings, dynamic-string map, chart legends) from the JSON.
  5. Idempotently patch the front-end (marker blocks "i18n-zh:begin/end"):
       index.html  : 简体中文 radio in Options, <script src="i18n_zh.js">, id for the Mods button
       game.js     : loadChinese(), 3-way language state, displayText hook, runtime strings
       d3-linegraph.js : legend + date-format hooks
       game.css    : CJK font fallback stack
     Revert front-end patches any time with:  git checkout -- out/html

Usage:
  python tools/i18n/inject_and_build.py [--allow-untranslated] [--no-compile] [--no-frontend]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

from common import (
    BUILD_DIR,
    DYNAMIC_JSON,
    I18N_DIR,
    OUT_HTML_DIR,
    QDISPLAYS_JSON,
    REPO_ROOT,
    SCENES_JSON,
    SOURCE_DIR,
    UI_JSON,
    iter_qdisplay_files,
    iter_scene_files,
    load_json,
    parse_source_file,
    read_text_lf,
    rel_posix,
    write_text_lf,
)
from dendry_parser import reconstruct

MARK_BEGIN = "i18n-zh:begin"
MARK_END = "i18n-zh:end"


# ----------------------------------------------------------------------------- helpers
def collect_translations(identity: bool = False) -> Dict[str, str]:
    tr: Dict[str, str] = {}
    for path in (SCENES_JSON, QDISPLAYS_JSON):
        doc = load_json(path, {"entries": []})
        for e in doc["entries"]:
            if e.get("status") == "obsolete":
                continue
            tgt = e["source"] if identity else (e.get("target") or "")
            if tgt.strip():
                tr[e["id"]] = tgt
    return tr


def materialize_source(dest_source_dir, translations: Optional[Dict[str, str]]) -> int:
    """Copy source/ to dest and rewrite translatable files. Returns number of files rewritten."""
    if dest_source_dir.exists():
        shutil.rmtree(dest_source_dir)
    shutil.copytree(SOURCE_DIR, dest_source_dir)
    n = 0
    if translations is None:
        return n
    for path in list(iter_scene_files()) + list(iter_qdisplay_files()):
        rel, segs = parse_source_file(path)
        text = reconstruct(segs, translations, rel)
        dest = dest_source_dir / path.relative_to(SOURCE_DIR)
        write_text_lf(dest, text)
        n += 1
    return n


def run_npm_compile(project_dir) -> int:
    node = shutil.which("node")
    if not node:
        print("node not found on PATH", file=sys.stderr)
        return 127
    # dendrynexus is a local dependency (`npm install` in repo root). dendry_win.js is a thin wrapper
    # that normalises Windows path separators (upstream parser only understands '/').
    cmd = [node, str(I18N_DIR / "dendry_win.js"), "compile", str(project_dir), "-f"]
    print("$", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(REPO_ROOT))


def run_validate(extra: List[str]) -> int:
    cmd = [sys.executable, str(I18N_DIR / "validate.py")] + extra
    return subprocess.call(cmd, cwd=str(I18N_DIR))


# ----------------------------------------------------------------------------- i18n_zh.js
def ui_maps() -> dict:
    ui = load_json(UI_JSON, {"entries": []})["entries"]
    dyn = load_json(DYNAMIC_JSON, {"entries": []})["entries"]
    maps = {"dom_id": {}, "dom_class": {}, "js": {}, "chart": {}, "css": {}, "meta": {}, "alert": {}}
    for e in ui:
        if e.get("status") == "obsolete":
            continue
        zh = (e.get("target") or "").strip() or e["source"]
        maps[e["type"]][e["scene_id"]] = {"en": e["source"], "zh": zh}
    dynamic = {}
    for e in dyn:
        if e.get("status") == "obsolete":
            continue
        zh = (e.get("target") or "").strip()
        if zh and zh != e["source"]:
            dynamic[e["source"]] = zh
    # Build readable Chinese labels for scene IDs shown in save-slot timestamps
    scene_titles = {
        "main": "主界面",
        "main.main_easy": "主界面",
        "root": "开局",
        "root.start": "开始界面",
        "root.1928_main": "1928年开局",
        "library": "资料库",
        "election_simulation": "选举模拟",
        "custom_difficulty": "自定义难度",
        "mod_loader": "模组",
        "credits": "致谢与参考文献",
        "game_over": "游戏结束",
    }
    scenes_doc = load_json(SCENES_JSON, {"entries": []})["entries"]
    for e in scenes_doc:
        if e.get("status") == "obsolete" or e.get("type") != "title":
            continue
        tgt = (e.get("target") or "").strip()
        if not tgt:
            continue
        fname = e["file"].rsplit("/", 1)[-1].replace(".scene.dry", "")
        sid = e["scene_id"]
        full_id = fname if sid == fname else f"{fname}.{sid}"
        scene_titles.setdefault(full_id, tgt)
    return {"maps": maps, "dynamic": dynamic, "scene_titles": scene_titles}


I18N_JS_TEMPLATE = r"""/* GENERATED by tools/i18n/inject_and_build.py - do not edit by hand. */
(function() {
  var DATA = __DATA__;
  var M = DATA.maps;
  var EXTRA_IDS = ['language_text', 'volume_label', 'mods_button'];  // not covered by the German map

  function pick(entry, zh) { return entry ? (zh ? entry.zh : entry.en) : undefined; }

  var api = {
    active: false,
    zh: function(key) { return M.js[key].zh; },
    t: function(key) {
      var e = M.js[key];
      return pick(e, api.active) !== undefined ? pick(e, api.active) : key;
    },
    // Called by game.js displayText for every plain-text item. Exact-match only.
    displayText: function(text) {
      if (api.active && typeof text === 'string') {
        if (M.js.continue_choice && text === M.js.continue_choice.en) {
          return M.js.continue_choice.zh;
        }
        if (Object.prototype.hasOwnProperty.call(DATA.dynamic, text)) {
          return DATA.dynamic[text];
        }
      }
      return text;
    },
    chart: function(name) {
      if (!api.active) { return name; }
      if (M.chart[name]) { return M.chart[name].zh; }
      return Object.prototype.hasOwnProperty.call(DATA.dynamic, name) ? DATA.dynamic[name] : name;
    },
    dateFormat: function() {
      return M.chart.date_format ? pick(M.chart.date_format, api.active) : '%b %Y';
    },
    _setText: function(id, text) {
      var el = document.getElementById(id);
      if (el) { el.textContent = text; }
    },
    _setIds: function(zh, only) {
      for (var id in M.dom_id) {
        if (only && only.indexOf(id) < 0) { continue; }
        api._setText(id, pick(M.dom_id[id], zh));
      }
    },
    _setClasses: function(zh) {
      for (var cls in M.dom_class) {
        var els = document.getElementsByClassName(cls);
        for (var i = 0; i < els.length; i++) { els[i].textContent = pick(M.dom_class[cls], zh); }
      }
    },
    _setMisc: function(zh) {
      // pause/play button keeps its current state
      var pb = document.getElementById('pause-button-text');
      if (pb) {
        var cur = pb.textContent;
        var isPlayState = (cur === M.js.play.en || cur === M.js.play.zh);
        pb.textContent = pick(isPlayState ? M.js.play : M.js.pause, zh);
      }
      // auto-save slot names + friendly scene names in save timestamps
      var cells = document.querySelectorAll('#saves_table td:first-child');
      var pre = M.js.auto_slot_prefix;
      for (var i = 0; i < cells.length; i++) {
        var m = cells[i].textContent.match(/^(?:Auto-|自动存档-|.*?-)(\d)$/);
        if (m && (cells[i].textContent.indexOf(pre.en) === 0 || cells[i].textContent.indexOf(pre.zh) === 0)) {
          cells[i].textContent = pick(pre, zh) + m[1];
        }
      }
      if (window.updateSaveButtons) { window.updateSaveButtons(); }
      // DOM-only title / header (info.dry title+author stay English: they key localStorage!)
      if (M.meta.document_title) { document.title = pick(M.meta.document_title, zh); }
      api._setText('game-title', pick(M.meta['game-title'], zh));
      // CSS generated content: header h2:before { content: "by" }
      var st = document.getElementById('i18n-zh-style');
      if (!st) { st = document.createElement('style'); st.id = 'i18n-zh-style'; document.head.appendChild(st); }
      st.textContent = zh && M.css.header_by ? 'header h2:before { content: "' + M.css.header_by.zh + '"; font-style: normal; }' : '';
      document.documentElement.lang = zh ? 'zh-CN' : 'en';
      document.body.classList.toggle('lang-zh', !!zh);
      window.pinnedCardsDescription = pick(M.js.pinned_cards_description, zh);
      window.handDescription = pick(M.js.hand_description, zh);
      window.deckDescription = pick(M.js.deck_description, zh);
    },
    translateSceneChrome: function() {
      var zh = api.active;
      var hd = document.querySelectorAll('.hand-description');
      for (var i = 0; i < hd.length; i++) {
        hd[i].textContent = pick(M.js.hand_description, zh);
      }
      var dd = document.querySelectorAll('.deck-description');
      for (var i = 0; i < dd.length; i++) {
        dd[i].textContent = pick(M.js.deck_description, zh);
      }
      var pd = document.querySelectorAll('.pinned-text-description');
      for (var i = 0; i < pd.length; i++) {
        var t = pd[i].textContent;
        if (!zh) { continue; }
        if (t === M.js.advisors_available.en) {
          pd[i].textContent = M.js.advisors_available.zh;
        } else if (t === M.js.advisors_cooldown_1.en) {
          pd[i].textContent = M.js.advisors_cooldown_1.zh;
        } else if (M.js.pinned_default && t === M.js.pinned_default.en) {
          pd[i].textContent = M.js.pinned_default.zh;
        } else {
          var m = t.match(/^Advisors - next action available in (\d+) months\.$/);
          if (m) {
            pd[i].textContent = M.js.advisors_cooldown_n.zh.replace('{n}', m[1]);
          }
        }
      }
    },
    // Translate save slot scene-id prefix visually (without touching localStorage)
    formatSaveInfo: function(raw, zh) {
      if (!raw || raw === 'Empty' || raw === M.js.empty_save_slot.zh) {
        return zh ? M.js.empty_save_slot.zh : 'Empty';
      }
      if (!zh) {
        return raw;
      }
      var m = raw.match(/^([^\n(]+)\n\(([^)]+)\)$/);
      if (!m) { return raw; }
      var sid = m[1].trim();
      var ts = m[2].trim();
      var titles = DATA.scene_titles || {};
      var label = titles[sid] || titles[sid.split('.')[0]] || sid;
      return label + '（' + ts + '）';
    },
    // Song filename -> readable bilingual title for Options "Currently playing"
    formatTrack: function(song) {
      if (!song) { return ''; }
      var clean = String(song).split('?')[0].split('#')[0];
      var base = clean.split('/').pop() || '';
      try { base = decodeURIComponent(base); } catch (e) {}
      var TRACK_TITLES = {
        "AUF_HOHEN_BERGEN_noise_reduced.mp3": "《在高山上》（Auf hohen Bergen）",
        "BAUERNKAPELLE.mp3": "《在窗边》（Beim Fensterln）",
        "FruhlingsliedMendelssohn.mp3": "门德尔松《春之歌》（Frühlingslied）",
        "LiedDerPompadour.mp3": "《蓬帕杜尔之歌》（Lied der Pompadour）",
        "MarekWeber.mp3": "《姑娘，怎能如此忠贞》（Fräulein, wie kann man nur so treu sein）",
        "DERLINDENBAUM_normalized.mp3": "舒伯特《菩提树》（Der Lindenbaum）",
        "Das_lila_lied_normalized.mp3": "《紫罗兰之歌》（Das lila Lied）",
        "Liebesleid_normalized.mp3": "克莱斯勒《爱的忧伤》（Liebesleid）",
        "SozialistenMarsch.mp3": "《社会主义者进行曲》（Sozialisten-Marsch）",
        "Wann_wir_schreiten_Seit_an_Seit.mp3": "《当我们并肩前行》（Wann wir schreiten Seit’ an Seit’）",
        "ZurSonne_zurFreiheit.mp3": "《向着太阳，向着自由》（Zur Sonne, zur Freiheit）",
        "arbeiter_marseille.mp3": "《德国工人马赛曲》（Deutsche Arbeiter-Marseillaise）",
        "Internationale-de_normalized.ogg": "《国际歌（德语版）》（Die Internationale）",
        "KommSusserTod.mp3": "巴赫《来吧，甜美的死亡》（Komm, süßer Tod）",
        "Warszawianka.mp3": "《华沙革命歌》（Warszawianka）",
        "ironfront_normalized.mp3": "《钢铁阵线进行曲》（Marsch der Eisernen Front）",
        "A_las_barricadas.ogg": "《奔向街垒》（A Las Barricadas）",
        "workers_of_vienna_normalized.mp3": "《维也纳的工人们》（Die Arbeiter von Wien）"
      };
      if (api.active && Object.prototype.hasOwnProperty.call(TRACK_TITLES, base)) {
        return TRACK_TITLES[base];
      }
      return base;
    },
    // Switch to Chinese (zh=true) or fully back to English (zh=false)
    apply: function(zh) {
      api.active = !!zh;
      api._setIds(zh);
      api._setClasses(zh);
      api._setMisc(zh);
      api.translateSceneChrome();
      if (window.updateSaveButtons) { window.updateSaveButtons(); }
      if (window.updateAudio) { window.updateAudio(); }
    },
    // Used after the German loader ran: German never translated these, restore English only for them
    restoreExtras: function() {
      api.active = false;
      api._setIds(false, EXTRA_IDS);
      api._setMisc(false);
      if (window.updateAudio) { window.updateAudio(); }
    }
  };
  window.i18nZh = api;
  // Alerts raised from inside .dry code blocks (e.g. custom_difficulty) are mapped by exact English text.
  var _alert = window.alert;
  window.alert = function(msg) {
    if (api.active) {
      for (var k in M.alert) { if (M.alert[k].en === msg) { msg = M.alert[k].zh; break; } }
    }
    return _alert.call(window, msg);
  };
}());
"""


def write_i18n_js() -> None:
    data = ui_maps()
    js = I18N_JS_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, indent=2))
    write_text_lf(OUT_HTML_DIR / "i18n_zh.js", js)
    print(f"wrote out/html/i18n_zh.js ({len(data['dynamic'])} dynamic strings)")


# ----------------------------------------------------------------------------- front-end patches
def _read(path):
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), nl


def _write(path, text, nl):
    path.write_bytes(text.replace("\n", nl).encode("utf-8"))


def patch_file(path, edits, name: str) -> None:
    """edits: list of (marker, anchor, replacement). Idempotent: skipped when marker present."""
    text, nl = _read(path)
    changed = False
    for marker, anchor, repl in edits:
        if marker in text:
            continue
        cnt = text.count(anchor)
        if cnt != 1:
            raise SystemExit(f"[{name}] anchor for '{marker}' found {cnt}x (expected 1): {anchor[:70]!r}")
        text = text.replace(anchor, repl)
        changed = True
    if changed:
        _write(path, text, nl)
    print(f"[{name}] {'patched' if changed else 'already up to date'}")


GAME_JS_BLOCK = """  // i18n-zh:begin (simplified Chinese; generated hooks, see tools/i18n)
  (function() {
      var _loadEnglish = window.loadEnglish;
      var _loadGerman = window.loadGerman;
      window.loadEnglish = function() { _loadEnglish(); window.i18nZh.apply(false); };
      window.loadGerman = function() { _loadGerman(); window.i18nZh.restoreExtras(); };
      window.loadChinese = function() {
          ui.loadGame('game-zh.json');
          dendryUI.language = "zh-CN";
          localStorage[game.title + '_language'] = "zh-CN";
          window.i18nZh.apply(true);
      };
      var _updateSaveButtons = window.updateSaveButtons;
      window.updateSaveButtons = function() {
          var zh = window.dendryUI.language == "zh-CN";
          var zhSave = window.i18nZh.zh('save_button_save'), zhLoad = window.i18nZh.zh('save_button_load');
          if (zh) {
              for (var element of document.getElementsByClassName("save_button")) {
                  if (element.textContent == "Save" || element.textContent == "Speichern") {
                      element.textContent = zhSave;
                  } else if (element.textContent == "Load" || element.textContent == "Laden") {
                      element.textContent = zhLoad;
                  }
              }
          } else {
              _updateSaveButtons();
              // restore English when coming back from Chinese
              for (var element of document.getElementsByClassName("save_button")) {
                  if (element.textContent == zhSave) { element.textContent = "Save"; }
                  else if (element.textContent == zhLoad) { element.textContent = "Load"; }
              }
          }
          var infos = document.getElementsByClassName("save_info");
          var prefix = (window.dendryUI && window.dendryUI.save_prefix) ? window.dendryUI.save_prefix : null;
          for (var j = 0; j < infos.length; j++) {
              var slotId = infos[j].id ? infos[j].id.replace('save_info_', '') : null;
              var rawTs = (prefix && slotId && localStorage[prefix + '_' + slotId])
                  ? localStorage[prefix + '_timestamp_' + slotId]
                  : null;
              if (rawTs) {
                  infos[j].textContent = window.i18nZh.formatSaveInfo(rawTs, zh);
              } else {
                  infos[j].textContent = window.i18nZh.formatSaveInfo(infos[j].textContent, zh);
              }
          }
      };
      var _onDisplayContent = window.onDisplayContent;
      window.onDisplayContent = function() {
          if (_onDisplayContent) { _onDisplayContent(); }
          window.i18nZh.translateSceneChrome();
      };
      // Hook BrowserUserInterface methods directly: displayPinnedCards/Hand/Decks run AFTER
      // onDisplayContent in dendrynexus, and main.scene.dry sets Q.pinnedCardsDescription.
      var _dendryModifyUI = window.dendryModifyUI;
      window.dendryModifyUI = function(dendryUI) {
          var ret = _dendryModifyUI ? _dendryModifyUI(dendryUI) : undefined;
          ['displayPinnedCards', 'displayHand', 'displayDecks'].forEach(function(fn) {
              var orig = dendryUI[fn];
              if (orig) {
                  dendryUI[fn] = function() {
                      var r = orig.apply(this, arguments);
                      window.i18nZh.translateSceneChrome();
                      return r;
                  };
              }
          });
          var origGameOver = dendryUI.getGameOverMsg;
          if (origGameOver) {
              dendryUI.getGameOverMsg = function() {
                  return window.i18nZh.active ? window.i18nZh.zh('game_over_msg') : origGameOver.apply(this, arguments);
              };
          }
          var origPop = dendryUI.populateSaveSlots;
          if (origPop) {
              dendryUI.populateSaveSlots = function() {
                  var r = origPop.apply(this, arguments);
                  if (window.updateSaveButtons) { window.updateSaveButtons(); }
                  return r;
              };
          }
          return ret;
      };
      var _populateOptions = window.populateOptions;
      window.populateOptions = function() {
          _populateOptions();
          if (window.dendryUI.language == "zh-CN") { $('#chinese')[0].checked = true; }
      };
      var _attachedAudio = null;
      function refreshAudioDisplay(song) {
          var now_playing = document.getElementById('currently_playing');
          if (!now_playing) { return; }
          var uiRef = window.dendryUI;
          var audioEl = uiRef && uiRef.currentAudio;
          if (audioEl && audioEl !== _attachedAudio) {
              _attachedAudio = audioEl;
              audioEl.addEventListener('play', function() { refreshAudioDisplay(); });
              audioEl.addEventListener('loadedmetadata', function() { refreshAudioDisplay(); });
          }
          var raw = song || (audioEl && (audioEl.currentSrc || audioEl.src)) || (uiRef && uiRef.currentAudioURL) || '';
          now_playing.textContent = window.i18nZh.formatTrack(raw);
      }
      window.updateAudio = refreshAudioDisplay;
      var _showOptions = window.showOptions;
      window.showOptions = function() {
          _showOptions();
          refreshAudioDisplay();
      };
      var _dendryModifyUI_audio = window.dendryModifyUI;
      window.dendryModifyUI = function(dendryUI) {
          var r = _dendryModifyUI_audio ? _dendryModifyUI_audio(dendryUI) : undefined;
          if (dendryUI && dendryUI.audio && !dendryUI._i18nAudioWrapped) {
              var origAudio = dendryUI.audio;
              dendryUI._i18nAudioWrapped = true;
              dendryUI.audio = function() {
                  var res = origAudio.apply(this, arguments);
                  refreshAudioDisplay();
                  return res;
              };
          }
          return r;
      };
  }());
  // i18n-zh:end

"""

CSS_BLOCK = """
/* i18n-zh:begin - CJK typography, embedded subset fonts & UI polish (generated by tools/i18n) */
@font-face {
  font-family: "SPD Noto Serif SC";
  src: url("fonts/NotoSerifSC-Subset.woff2") format("woff2");
  font-weight: 300 900;
  font-style: normal;
  font-display: swap;
}
@font-face {
  font-family: "SPD Zhuque Fangsong";
  src: url("fonts/ZhuqueFangsong-Subset.woff2") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

/* Main narrative & sidebar reading canvas: print-grade Noto Serif SC */
body.lang-zh {
  font-family: "SPD Noto Serif SC", "Source Han Serif SC", "Noto Serif CJK SC", "Songti SC", "STSong",
               "SimSun", "Minion Pro", Georgia, serif;
  line-height: 175%;
  word-break: normal;
  overflow-wrap: break-word;
  font-variant-numeric: tabular-nums;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* High-density / small-size UI chrome & charts: crisp sans-serif */
body.lang-zh button,
body.lang-zh input,
body.lang-zh select,
body.lang-zh #header-links,
body.lang-zh .tab_button,
body.lang-zh .card-caption,
body.lang-zh .card-tooltip,
body.lang-zh .overlay_top,
body.lang-zh .overlay_top table,
body.lang-zh svg text {
  font-family: "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC",
               "SPD Noto Serif SC", sans-serif;
}

/* Replace ugly browser-synthesized CJK oblique with upright Zhuque Fangsong (1932 Republican-era type) */
body.lang-zh em,
body.lang-zh ul.choices li div.subtitle,
body.lang-zh header h2:before,
body.lang-zh blockquote,
body.lang-zh blockquote *,
body.lang-zh blockquote.attribution {
  font-family: "SPD Zhuque Fangsong", "FangSong", "STFangsong",
               "SPD Noto Serif SC", serif;
  font-style: normal;
}
body.lang-zh em {
  letter-spacing: 0.02em;
}
body.lang-zh #content p em {
  color: #6b2416;
}
body.lang-zh.dark-mode #content p em {
  color: #f4dfc0;
}
body.lang-zh strong {
  font-weight: 700;
}
body.lang-zh ul.choices li div.subtitle {
  opacity: 0.88;
  font-size: 0.94em;
  margin-top: 0.22em;
}
body.lang-zh blockquote {
  line-height: 180%;
  opacity: 0.94;
}

body.lang-zh #content p,
body.lang-zh #stats_sidebar,
body.lang-zh .card,
body.lang-zh .tab_button {
  text-align: left;
  overflow-wrap: break-word;
}
/* Chinese narrative + card/table hybrid layout: drop awkward 1em indent */
body.lang-zh #content p,
body.lang-zh .hand-description,
body.lang-zh .deck-description,
body.lang-zh .pinned-text-description {
  text-indent: 0;
}
body.lang-zh .tooltip-text {
  display: inline-block;
  text-decoration-line: underline;
  text-decoration-style: dotted;
  text-decoration-color: rgba(144, 0, 0, 0.42);
  text-underline-offset: 3px;
}
body.lang-zh.dark-mode .tooltip-text {
  text-decoration-color: rgba(255, 160, 160, 0.48);
}
body.lang-zh .tab_button { white-space: nowrap; }
/* uppercase + wide tracking is meaningless for CJK headings; remove ghosting white shadow in dark mode */
body.lang-zh #content h1,
body.lang-zh #qualities h1 {
  text-transform: none;
  letter-spacing: 0.06em;
  font-weight: 600;
  text-shadow: 0 1px 0 rgba(255, 255, 255, 0.6);
}
body.lang-zh.dark-mode #content h1,
body.lang-zh.dark-mode #qualities h1 {
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.65);
}

/* Save/Load & Options overlay polish (high-contrast backdrop, no button wrapping) */
body.lang-zh .overlay {
  background: rgba(0, 0, 0, 0.72);
  backdrop-filter: blur(2px);
}
body.lang-zh .overlay_top {
  max-width: min(620px, 94vw);
  margin: 56px auto;
  padding: 20px 24px;
  background: rgba(26, 24, 22, 0.94);
  backdrop-filter: blur(8px);
  border: 1px solid rgba(255, 255, 255, 0.28);
  border-radius: 6px;
  box-shadow: 0 16px 42px rgba(0, 0, 0, 0.55);
  color: #f2eee6;
}
body.lang-zh #saves_table.overlay_top {
  max-width: min(700px, 94vw);
  width: 100%;
  border-collapse: separate;
  border-spacing: 8px 10px;
}
body.lang-zh #saves_table td {
  vertical-align: middle;
}
body.lang-zh #saves_table td:first-child {
  white-space: nowrap;
  min-width: 5.2em;
  color: #d8d0c2;
  font-weight: bold;
}
body.lang-zh #saves_table .save_info {
  min-width: 12em;
  width: 100%;
  color: #ece6da;
  line-height: 1.45;
  font-size: 0.94em;
}
body.lang-zh #options table {
  width: 100%;
  border-collapse: collapse;
}
body.lang-zh #options td {
  padding: 5px 6px;
  vertical-align: middle;
}
body.lang-zh #options td:first-child {
  text-align: left;
  color: #e6dfd3;
  white-space: nowrap;
}
body.lang-zh .lang-choices {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  justify-content: flex-end;
  align-items: center;
}
body.lang-zh .lang-choice {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
  cursor: pointer;
}
body.lang-zh .overlay_top hr {
  border: none;
  border-top: 1px solid rgba(255, 255, 255, 0.14);
  margin: 2px 0;
}
body.lang-zh .overlay_top button {
  white-space: nowrap;
  padding: 4px 12px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.28);
  background: rgba(255, 255, 255, 0.1);
  color: #f5f2eb;
  cursor: pointer;
  font-size: 0.9em;
  transition: background 0.15s, border-color 0.15s;
}
body.lang-zh .overlay_top button:hover {
  background: rgba(255, 255, 255, 0.22);
  border-color: rgba(255, 255, 255, 0.55);
}
body.lang-zh .overlay_top button.close_button {
  background: rgba(153, 0, 0, 0.72);
  border-color: rgba(255, 160, 160, 0.45);
}
body.lang-zh .overlay_top button.close_button:hover {
  background: rgba(185, 20, 20, 0.9);
}
body.lang-zh .overlay_top input[type="file"] {
  color: #d8d0c2;
  font-size: 0.9em;
}

/* Card hover & tooltip viewport protection */
body.lang-zh a.card,
body.lang-zh div.blank-card {
  border-radius: 3px;
}
body.lang-zh a.card {
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}
body.lang-zh a.card:hover {
  left: 0;
  top: 0;
  transform: translate(-3px, -3px);
}
body.lang-zh .card-tooltip {
  width: 210px;
  max-width: min(230px, 48vw);
  padding: 0.55em 0.75em;
  border-radius: 4px;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
  line-height: 1.5;
  text-align: left;
  color: var(--text-color);
}
/* 3rd card in a 3-column row pops tooltip to the left so it stays inside the viewport */
body.lang-zh .card-in-hand:nth-child(3n) .card-tooltip,
body.lang-zh .pinned-card:nth-child(3n) .card-tooltip,
body.lang-zh .deck:nth-child(3n) .card-tooltip {
  left: auto;
  right: 105%;
}
@media screen and (max-width: 720px) {
  body.lang-zh .card-tooltip,
  body.lang-zh .card-in-hand:nth-child(3n) .card-tooltip,
  body.lang-zh .pinned-card:nth-child(3n) .card-tooltip,
  body.lang-zh .deck:nth-child(3n) .card-tooltip {
    left: 0;
    right: auto;
    top: 104%;
  }
}
/* i18n-zh:end */
"""


def patch_frontend() -> None:
    d = OUT_HTML_DIR
    # ---- index.html
    patch_file(
        d / "index.html",
        [
            (
                "id=\"chinese\"",
                '                    <td>\n'
                '                        <label id="english_label" for="english">English</label>\n'
                '                    </td>\n'
                '                    <td>\n'
                '                        <input type="radio" id="english" name="language" value="1" onclick="window.loadEnglish();">\n'
                '                    </td>\n'
                '                    <td>\n'
                '                        <label id="german_label" for="german">Deutsch</label>\n'
                '                    </td>\n'
                '                    <td>\n'
                '                        <input type="radio" id="german" name="language" value="0" onclick="window.loadGerman();">\n'
                '                    </td>\n',
                '                    <td colspan="4">\n'
                '                        <!-- i18n-zh:begin -->\n'
                '                        <div class="lang-choices">\n'
                '                            <label class="lang-choice" id="english_label" for="english"><input type="radio" id="english" name="language" value="1" onclick="window.loadEnglish();"><span>English</span></label>\n'
                '                            <label class="lang-choice" id="german_label" for="german"><input type="radio" id="german" name="language" value="0" onclick="window.loadGerman();"><span>Deutsch</span></label>\n'
                '                            <label class="lang-choice" id="chinese_label" for="chinese"><input type="radio" id="chinese" name="language" value="2" onclick="window.loadChinese();"><span>简体中文</span></label>\n'
                '                        </div>\n'
                '                        <!-- i18n-zh:end -->\n'
                '                    </td>\n',
            ),
            (
                "i18n_zh.js",
                '    <script src="game.js"></script>\n',
                '    <script src="i18n_zh.js"></script> <!-- i18n-zh -->\n    <script src="game.js"></script>\n',
            ),
            (
                'id="mods_button"',
                '<button onclick="window.showMods();">Mods</button>',
                '<button onclick="window.showMods();" id="mods_button">Mods</button>',
            ),
        ],
        "index.html",
    )
    # ---- game.js (replace existing i18n-zh block cleanly when already injected)
    gjs_text, gjs_nl = _read(d / "game.js")
    gjs_block_re = re.compile(r"  // i18n-zh:begin.*?// i18n-zh:end\n\n?", re.S)
    if gjs_block_re.search(gjs_text):
        new_gjs = gjs_block_re.sub(GAME_JS_BLOCK, gjs_text, count=1)
        if new_gjs != gjs_text:
            _write(d / "game.js", new_gjs, gjs_nl)
            print("[game.js] updated i18n-zh block")
    patch_file(
        d / "game.js",
        [
            ("i18n-zh:begin", "  window.dendryModifyUI = main;\n", "  window.dendryModifyUI = main;\n" + GAME_JS_BLOCK),
            (
                "i18nZh.t('pause')",
                "document.getElementById('pause-button-text').textContent = \"Pause\";",
                "document.getElementById('pause-button-text').textContent = window.i18nZh.t('pause'); // i18n-zh",
            ),
            (
                "i18nZh.t('play')",
                "document.getElementById('pause-button-text').textContent = \"Play\";",
                "document.getElementById('pause-button-text').textContent = window.i18nZh.t('play'); // i18n-zh",
            ),
            (
                "i18nZh.t('polls_unavailable_alert')",
                "window.alert('Polls are not available in historical mode.');",
                "window.alert(window.i18nZh.t('polls_unavailable_alert')); // i18n-zh",
            ),
            (
                "i18nZh.displayText",
                "  window.displayText = function(text) {\n      return text;\n  };",
                "  window.displayText = function(text) {\n      return window.i18nZh.displayText(text); // i18n-zh\n  };",
            ),
            (
                "loadChinese();",
                '        if (localStorage[game.title + \'_language\'] == "de") {\n            window.loadGerman();\n        }',
                '        if (localStorage[game.title + \'_language\'] == "de") {\n            window.loadGerman();\n        } else if (localStorage[game.title + \'_language\'] == "zh-CN") { // i18n-zh\n            window.loadChinese();\n        }',
            ),
            (
                "i18nZh.t('pinned_cards_description')",
                '    window.pinnedCardsDescription = "Advisor cards - actions are only usable once per 6 months.";',
                "    window.pinnedCardsDescription = window.i18nZh.t('pinned_cards_description'); // i18n-zh",
            ),
        ],
        "game.js",
    )
    # ---- d3-linegraph.js
    text, nl = _read(d / "d3-linegraph.js")
    if "i18nZh" not in text:
        if text.count("d3.timeFormat('%b %Y')") != 2 or text.count(".text(s => partyNames[s[0].series])") != 1:
            raise SystemExit("[d3-linegraph.js] anchors not found as expected")
        text = text.replace("d3.timeFormat('%b %Y')", "d3.timeFormat(window.i18nZh ? window.i18nZh.dateFormat() : '%b %Y') /* i18n-zh */")
        text = text.replace(
            ".text(s => partyNames[s[0].series])",
            ".text(s => window.i18nZh ? window.i18nZh.chart(partyNames[s[0].series]) : partyNames[s[0].series]) /* i18n-zh */",
        )
        _write(d / "d3-linegraph.js", text, nl)
        print("[d3-linegraph.js] patched")
    else:
        print("[d3-linegraph.js] already up to date")
    # ---- game.css
    css, nl = _read(d / "game.css")
    block_re = re.compile(r"\n?/\* i18n-zh:begin.*?/\* i18n-zh:end \*/\n", re.S)
    new_css = block_re.sub("", css).rstrip("\n") + "\n" + CSS_BLOCK
    if new_css != css:
        _write(d / "game.css", new_css, nl)
        print("[game.css] patched")
    else:
        print("[game.css] already up to date")


# ----------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow-untranslated", action="store_true", help="dev build: untranslated text stays English")
    ap.add_argument("--no-compile", action="store_true", help="only write .build_zh/source, skip dendrynexus")
    ap.add_argument("--no-frontend", action="store_true", help="skip i18n_zh.js and out/html patches")
    args = ap.parse_args()

    vargs = ["--allow-untranslated"] if args.allow_untranslated else []
    if run_validate(vargs) != 0:
        print("\nvalidate.py reported errors -> build aborted. Nothing was written.", file=sys.stderr)
        return 2

    translations = collect_translations()
    n = materialize_source(BUILD_DIR / "source", translations)
    print(f"rewrote {n} files into {rel_posix(BUILD_DIR / 'source')} ({len(translations)} translated entries)")

    if not args.no_compile:
        if run_npm_compile(BUILD_DIR) != 0:
            print("dendrynexus compile FAILED", file=sys.stderr)
            return 3
        built = BUILD_DIR / "out" / "game.json"
        if not built.exists():
            print(f"expected {built} not found", file=sys.stderr)
            return 3
        shutil.copyfile(built, OUT_HTML_DIR / "game-zh.json")
        print("wrote out/html/game-zh.json")

    if not args.no_frontend:
        write_i18n_js()
        patch_frontend()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
