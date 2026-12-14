#!/usr/bin/env python3
"""
English UI string catalog for front-end files that are NOT .scene.dry.

This is the single source of truth for the "ui.json" entries. The English strings
mirror out/html/index.html, out/html/game.js (loadEnglish map), out/html/d3-linegraph.js
and the legends hard-coded in library.scene.dry's on-display block.

Entry kinds (field `scene_id` holds the DOM key / runtime key):
  dom_id     - element.textContent replaced by element id
  dom_class  - element.textContent replaced for every element with the class
  js         - runtime strings used by game.js (window.i18n.t(key))
  chart      - legends / labels drawn by d3-linegraph.js (looked up by English text)
  css        - strings living in CSS (e.g. header h2:before { content: "by" })
  meta       - document <title> / #game-title / #game-author (DOM only! never info.dry)
"""

from __future__ import annotations

from typing import List

from common import make_entry_id, sha256_short

UI_FILE = "out/html/index.html"
JS_FILE = "out/html/game.js"
CHART_FILE = "out/html/d3-linegraph.js"
CSS_FILE = "out/html/game.css"

# (kind, key, English source, file)
UI_CATALOG = [
    # --- top-level tabs / header links (game.js text_label_map_ids) ---
    ("dom_id", "main_tab", "Main", UI_FILE),
    ("dom_id", "politics_tab", "Politics", UI_FILE),
    ("dom_id", "paramilitary_tab", "Defense", UI_FILE),
    ("dom_id", "poll_tab", "Polls", UI_FILE),
    ("dom_id", "stats-link", "Library", UI_FILE),
    ("dom_id", "save-link", "Save/Load", UI_FILE),
    ("dom_id", "options-link", "Options", UI_FILE),
    # --- options overlay ---
    ("dom_id", "currently_playing_text", "Currently playing:", UI_FILE),
    ("dom_id", "music_header_text", "Music", UI_FILE),
    ("dom_id", "next_song_text", "Next song", UI_FILE),
    ("dom_id", "settings_text", "Settings", UI_FILE),
    ("dom_id", "backgrounds_text", "Backgrounds:", UI_FILE),
    ("dom_id", "event_images_text", "Event images:", UI_FILE),
    ("dom_id", "animations_text", "Animations:", UI_FILE),
    ("dom_id", "music_text", "Music:", UI_FILE),
    ("dom_id", "color_scheme_text", "Color scheme:", UI_FILE),
    ("dom_id", "light_mode_label", "Light mode", UI_FILE),
    ("dom_id", "dark_mode_label", "Dark mode", UI_FILE),
    ("dom_id", "font_size_text", "Font size:", UI_FILE),
    ("dom_id", "decrease_font_button", "- decrease", UI_FILE),
    ("dom_id", "increase_font_button", "+ increase", UI_FILE),
    ("dom_id", "import_save_label", "Import save file:", UI_FILE),
    # --- items the German version never translated (found in audit) ---
    ("dom_id", "language_text", "Language (will restart game):", UI_FILE),
    ("dom_id", "volume_label", "Volume:", UI_FILE),
    ("dom_id", "mods_button", "Mods", UI_FILE),  # id added by inject_and_build
    # --- classes ---
    ("dom_class", "delete_button", "Delete", UI_FILE),
    ("dom_class", "export_button", "Export", UI_FILE),
    ("dom_class", "load_button", "Load", UI_FILE),
    ("dom_class", "label_on", "On", UI_FILE),
    ("dom_class", "label_off", "Off", UI_FILE),
    ("dom_class", "close_button", "Close", UI_FILE),
    # --- runtime strings in game.js ---
    ("js", "save_button_save", "Save", JS_FILE),
    ("js", "save_button_load", "Load", JS_FILE),
    ("js", "pause", "Pause", JS_FILE),
    ("js", "play", "Play", JS_FILE),
    ("js", "polls_unavailable_alert", "Polls are not available in historical mode.", JS_FILE),
    (
        "js",
        "pinned_cards_description",
        "Advisor cards - actions are only usable once per 6 months.",
        JS_FILE,
    ),
    ("js", "auto_slot_prefix", "Auto-", UI_FILE),
    ("js", "empty_save_slot", "Empty", JS_FILE),
    ("js", "hand_description", "Hand - click a card to play.", JS_FILE),
    ("js", "deck_description", "Decks - click a deck to draw a card.", JS_FILE),
    ("js", "advisors_available", "Advisors - an action is available.", "source/scenes/main.scene.dry"),
    ("js", "advisors_cooldown_1", "Advisors - next action available in 1 month.", "source/scenes/main.scene.dry"),
    ("js", "advisors_cooldown_n", "Advisors - next action available in {n} months.", "source/scenes/main.scene.dry"),
    ("js", "pinned_default", "Pinned cards - click a card to play.", JS_FILE),
    ("js", "game_over_msg", "Game Over (reload to read again)", JS_FILE),
    ("js", "continue_choice", "Continue...", JS_FILE),
    ("alert", "saved", "Saved.", JS_FILE),
    ("alert", "loaded", "Loaded.", JS_FILE),
    ("alert", "no_save", "No save available.", JS_FILE),
    ("alert", "saves_disabled", "Saving and loading is currently disabled.", JS_FILE),
    # --- chart legends (d3-linegraph.js defaults + library.scene.dry on-display) ---
    ("chart", "Others", "Others", CHART_FILE),
    ("chart", "Other", "Other", CHART_FILE),
    ("chart", "Inflation", "Inflation", "source/scenes/library.scene.dry"),
    ("chart", "Unemployment", "Unemployment", "source/scenes/library.scene.dry"),
    ("chart", "Center", "Center", "source/scenes/library.scene.dry"),
    ("chart", "Z + BVP", "Z + BVP", CHART_FILE),
    ("chart", "date_format", "%b %Y", CHART_FILE),  # d3.timeFormat pattern, target e.g. "%Y年%-m月"
    # --- window.alert() strings hard-coded inside .dry JS blocks (code must stay untouched) ---
    (
        "alert",
        "annual_income_alert",
        "Annual income must be greater than 0 in historical mode - setting to 1.",
        "source/scenes/custom_difficulty.scene.dry",
    ),
    # --- CSS generated content ---
    ("css", "header_by", "by", CSS_FILE),
    # --- document / header DOM text (DOM ONLY; info.dry title/author are never changed) ---
    ("meta", "document_title", "Social Democracy: An Alternate History - Autumn Chen", UI_FILE),
    ("meta", "game-title", "Social Democracy: An Alternate History", UI_FILE),
    ("meta", "language_name", "English", UI_FILE),
]


def build_ui_entries() -> List[dict]:
    entries: List[dict] = []
    for idx, (kind, key, source, file) in enumerate(UI_CATALOG):
        entries.append(
            {
                "id": make_entry_id(file, key, kind, 0),
                "file": file,
                "scene_id": key,
                "type": kind,
                "source": source,
                "source_hash": sha256_short(source),
                "target": "",
                "status": "new",
            }
        )
    return entries
