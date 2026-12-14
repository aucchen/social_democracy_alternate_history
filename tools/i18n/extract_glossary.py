#!/usr/bin/env python3
"""
extract_glossary.py - build tools/i18n/glossary_draft.json (phase 3).

Mines the English source text for terms that need ONE locked Chinese rendering before bulk
translation: acronyms, parties/organisations, newspapers & works, historical persons, places,
policy / institution terms and other frequent proper nouns.

Every entry has:  term, count, files, contexts (2 snippets), kind, expansion (if the game itself
spells the acronym out), suggestion (AI draft - REVIEW ME), target (empty: filled by you when locking),
status ("draft" -> "locked").  Locked terms go to tools/i18n/glossary.json (same schema).

Usage: python tools/i18n/extract_glossary.py [--min-count 2]
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Tuple

from common import (
    GLOSSARY_DRAFT,
    I18N_DIR,
    SCENES_JSON,
    UI_JSON,
    DYNAMIC_JSON,
    QDISPLAYS_JSON,
    load_json,
    save_json,
)
from validate import visible_text

EXCLUDE_FILES = {"source/scenes/credits.scene.dry"}  # bibliography skews counts

# ---------------------------------------------------------------- seed knowledge (AI draft suggestions)
# Only suggestions: the human reviewer locks the final 译名.
SUGGEST = {
    # parties
    "SPD": "德国社会民主党（社民党）", "KPD": "德国共产党", "USPD": "德国独立社会民主党",
    "NSDAP": "国家社会主义德意志工人党（纳粹党）", "DNVP": "德意志民族人民党", "DVP": "德意志人民党",
    "DDP": "德意志民主党", "DStP": "德意志国家党", "Z": "中央党", "BVP": "巴伐利亚人民党",
    "SAPD": "德国社会主义工人党", "Center": "中央党", "Centre": "中央党", "Zentrum": "中央党",
    # organisations
    "ADGB": "德国工会总联合会", "SA": "冲锋队", "SS": "党卫队", "RFB": "红色前线战士同盟",
    "Reichsbanner": "国旗团（黑红金国旗团）", "Reichswehr": "国防军", "Stahlhelm": "钢盔团",
    "Iron Front": "铁阵线", "Eiserne Front": "铁阵线", "Popular Front": "人民阵线", "United Front": "统一战线",
    "Reichstag": "国会", "Reichsrat": "帝国参议院", "Landtag": "邦议会", "Reich": "德国（帝国）",
    "Gestapo": "盖世太保", "Comintern": "共产国际", "SFIO": "法国工人国际支部（SFIO）",
    "WTB": "WTB计划（沃伊蒂因斯基-塔尔诺-鲍姆计划）", "KPO": "德国共产党（反对派）",
    # newspapers / works
    "Vorwärts": "《前进报》", "Die Rote Fahne": "《红旗报》", "Rote Fahne": "《红旗报》",
    "Der Angriff": "《进攻报》", "Völkischer Beobachter": "《人民观察家报》",
    "Die Weltbühne": "《世界舞台》", "Weltbühne": "《世界舞台》", "Frankfurter Zeitung": "《法兰克福报》",
    "Vossische Zeitung": "《福斯报》", "Berliner Tageblatt": "《柏林日报》", "Mein Kampf": "《我的奋斗》",
    # persons
    "Hindenburg": "兴登堡", "Hitler": "希特勒", "Goebbels": "戈培尔", "Göring": "戈林", "Goring": "戈林",
    "Brüning": "布吕宁", "Papen": "帕彭", "Schleicher": "施莱歇尔", "Thälmann": "台尔曼", "Thalmann": "台尔曼",
    "Braun": "布劳恩", "Severing": "泽韦林", "Wels": "韦尔斯", "Breitscheid": "布赖特沙伊德",
    "Hilferding": "希法亭", "Müller": "米勒", "Marx": "马克思（威廉·马克思，需与卡尔·马克思区分）",
    "Stresemann": "施特雷泽曼", "Kautsky": "考茨基", "Luxemburg": "卢森堡", "Liebknecht": "李卜克内西",
    "Ebert": "艾伯特", "Scheidemann": "谢德曼", "Noske": "诺斯克", "Ossietzky": "奥西茨基",
    "Einstein": "爱因斯坦", "Münzenberg": "明岑贝格", "Munzenberg": "明岑贝格", "Adenauer": "阿登纳",
    "Eckener": "埃肯纳", "Gessler": "格斯勒", "Schumacher": "舒马赫", "Seldte": "泽尔特",
    "Juchacz": "尤哈茨", "Leipart": "莱帕特", "Siemsen": "西姆森", "Leber": "莱贝尔", "Wirth": "维尔特",
    "Keudell": "科伊德尔", "Bumke": "布姆克", "Großmann": "格罗斯曼", "Mierendorff": "米伦多夫",
    "Röhm": "罗姆", "Strasser": "施特拉塞", "Bebel": "倍倍尔", "Lenin": "列宁", "Stalin": "斯大林",
    "Trotsky": "托洛茨基", "Bernstein": "伯恩施坦", "Mussolini": "墨索里尼",
    # places / institutions
    "Prussia": "普鲁士", "Bavaria": "巴伐利亚", "Saxony": "萨克森", "Thuringia": "图林根", "Hesse": "黑森",
    "Baden": "巴登", "Württemberg": "符腾堡", "Hamburg": "汉堡", "Berlin": "柏林", "Weimar": "魏玛",
    "Rhineland": "莱茵兰", "Ruhr": "鲁尔", "Silesia": "西里西亚", "Austria": "奥地利", "Vienna": "维也纳",
    "Soviet Union": "苏联", "Versailles": "凡尔赛", "Locarno": "洛迦诺", "Munich": "慕尼黑",
    "Weimar Republic": "魏玛共和国", "Dawes Plan": "道威斯计划", "Young Plan": "杨格计划",
    "Enabling Act": "授权法案", "Article 48": "第48条（紧急状态条款）", "Great Depression": "大萧条",
    "Beer Hall Putsch": "啤酒馆政变", "Kapp Putsch": "卡普政变", "Prussian coup": "普鲁士政变",
}

PERSON_SEED = {
    "Hindenburg", "Hitler", "Goebbels", "Göring", "Goring", "Brüning", "Papen", "Schleicher", "Thälmann", "Thalmann",
    "Braun", "Severing", "Wels", "Breitscheid", "Hilferding", "Müller", "Marx", "Stresemann", "Kautsky",
    "Luxemburg", "Liebknecht", "Ebert", "Scheidemann", "Noske", "Ossietzky", "Einstein", "Münzenberg",
    "Munzenberg", "Adenauer", "Eckener", "Gessler", "Schumacher", "Seldte", "Juchacz", "Leipart", "Siemsen",
    "Leber", "Wirth", "Keudell", "Bumke", "Großmann", "Mierendorff", "Röhm", "Strasser", "Bebel", "Lenin",
    "Stalin", "Trotsky", "Bernstein", "Mussolini", "Mann", "Rosenfeld", "Brandler", "Remmele", "Neumann",
}
PLACE_SEED = {
    "Prussia", "Bavaria", "Saxony", "Thuringia", "Hesse", "Baden", "Württemberg", "Hamburg", "Berlin", "Weimar",
    "Rhineland", "Ruhr", "Silesia", "Austria", "Vienna", "Soviet Union", "Versailles", "Locarno", "Munich",
    "Germany", "France", "Britain", "Italy", "Poland", "Russia", "Czechoslovakia", "Saarland", "Danzig",
    "Oldenburg", "Mecklenburg", "Anhalt", "Brunswick", "Lippe", "Schleswig-Holstein", "Hanover", "Cologne",
    "Frankfurt", "Leipzig", "Dresden", "Königsberg", "Switzerland", "Spain", "Hungary", "Netherlands",
}
FIRST_NAMES = {
    "Otto", "Paul", "Rudolf", "Anna", "Kurt", "Heinrich", "Ernst", "Wilhelm", "Friedrich", "Carl", "Karl", "Franz",
    "Julius", "Hermann", "Joseph", "Adolf", "Gustav", "Rosa", "Thomas", "Albert", "Konrad", "Hans", "Erich",
    "Theodor", "Willi", "Gregor", "Ludwig", "Philipp", "Max", "Hugo", "Wilhelmine", "Marie", "Clara", "Toni",
    "Carlo", "Eduard", "August", "Walter", "Fritz", "Georg", "Hjalmar", "Arthur", "Alfred", "Wolfgang",
}
ORG_KEYWORDS = {
    "Party", "Union", "Federation", "League", "Front", "Alliance", "Association", "Committee", "Congress",
    "Council", "Movement", "Army", "Police", "Bank", "Court", "Ministry", "Chamber", "Government", "Cabinet",
    "Republic", "Bund", "Reichsbanner", "Reichstag", "Reichswehr", "Brigade", "Guard", "Corps", "Office",
    "Department", "Commission", "Conference", "International", "Society", "Church", "University", "Institute",
    "Organization", "Organisation", "Trade", "Workers", "Socialist", "Communist", "Democratic", "National",
}
POLICY_KEYWORDS = {
    "policy", "tax", "taxes", "insurance", "reform", "decree", "coalition", "parliament", "union", "wage",
    "wages", "tariff", "tariffs", "reparations", "emergency", "constitution", "constitutional", "welfare",
    "unemployment", "inflation", "budget", "deficit", "nationalization", "socialization", "strike", "militia",
    "paramilitary", "propaganda", "referendum", "election", "elections", "veto", "amnesty", "concordat", "plan",
    "act", "law", "treaty", "pact", "loan", "currency", "agrarian", "curriculum", "disarmament", "fascism",
    "fascist", "antisemitism", "republic", "democracy", "revolution", "capitalism", "socialism", "marxism",
}
STOPWORDS = set("""a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having he her here
hers herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off on once
only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves
then there these they this those through to too under until up very was we were what when where which while who whom
why will with would you your yours yourself yourselves may might must shall us one two three four five six many much
every even still yet however thus therefore since though although whether within without upon among per""".split())
MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
GENERIC_CAPS = MONTHS | {"The", "A", "An", "This", "That", "These", "Those", "It", "We", "Our", "You", "Your",
                         "He", "She", "They", "I", "If", "In", "On", "At", "As", "But", "And", "Or", "So", "Is",
                         "Are", "Was", "Were", "Be", "To", "Of", "For", "By", "With", "From", "Not", "No", "All",
                         "Some", "Any", "Each", "Every", "What", "When", "Where", "Who", "Why", "How", "After",
                         "Before", "During", "While", "Although", "However", "Despite", "Since", "Until", "Now",
                         "There", "Here", "Then", "Thus", "Also", "Perhaps", "Yes", "Don", "Do", "Let", "Will",
                         "Would", "Can", "Could", "Should", "May", "Might", "Must", "Other", "Many", "Most",
                         "More", "Such", "Their", "His", "Her", "Its", "My", "Choose", "Continue", "Back", "Next"}

CONNECTORS = {"of", "the", "for", "and", "von", "zu", "der", "die", "das", "und", "de", "vom", "van", "in"}
WORD = r"[A-ZÄÖÜ][A-Za-zÄÖÜäöüß’'\-\.]*[A-Za-zäöüß]"
CAP_PHRASE_RE = re.compile(rf"\b{WORD}(?:\s+(?:(?:{'|'.join(CONNECTORS)})\s+)*{WORD})*")
ACRONYM_RE = re.compile(r"\b[A-Z]{2,7}\b|\b[A-Z]\b(?=\s*(?:\+|\(|party|Party))")
EMPH_RE = re.compile(r"(?<!\*)\*([^*\n]{3,90})\*(?!\*)")
TITLE_EXPANSION_RE = re.compile(r'title="([^"]+)"[^>]*>\s*(?:<[^>]+>)*\s*([A-Z][A-Za-z]{1,7})\s*<')
PAREN_EXPANSION_RE = re.compile(rf"((?:{WORD})(?:\s+(?:(?:{'|'.join(CONNECTORS)})\s+)*{WORD})+)\s*\(([A-Z]{{2,7}})\)")


class Acc:
    def __init__(self):
        self.count = Counter()
        self.files: Dict[str, set] = defaultdict(set)
        self.ctx: Dict[str, List[str]] = defaultdict(list)

    def add(self, term: str, file: str, text: str, pos: int, end: int) -> None:
        self.count[term] += 1
        self.files[term].add(file)
        if len(self.ctx[term]) < 2:
            s = max(0, pos - 55)
            e = min(len(text), end + 55)
            snippet = text[s:e].replace("\n", " ").strip()
            self.ctx[term].append(("…" if s else "") + snippet + ("…" if e < len(text) else ""))


def clean_for_mining(text: str) -> str:
    t = visible_text(text)
    t = re.sub(r"\*+|_{2,}", "", t)
    t = t.replace("&amp;", "&").replace("&nbsp;", " ")
    t = re.sub(r"\s+", " ", t)
    return t


def sentence_initial(text: str, pos: int) -> bool:
    prefix = text[:pos].rstrip()
    if not prefix:
        return True
    return prefix[-1] in ".!?:;\"“”‘—–-(" and True


def make_entry(term, acc: Acc, kind: str, expansion: str = "") -> dict:
    return {
        "term": term,
        "kind": kind,
        "count": acc.count[term],
        "files": len(acc.files[term]),
        "contexts": acc.ctx[term],
        "expansion": expansion,
        "suggestion": SUGGEST.get(term, ""),
        "target": "",
        "status": "draft",
        "note": "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-count", type=int, default=2)
    args = ap.parse_args()

    entries = [e for e in load_json(SCENES_JSON, {"entries": []})["entries"] if e.get("status") != "obsolete"]
    entries += [e for e in load_json(QDISPLAYS_JSON, {"entries": []})["entries"] if e.get("status") != "obsolete"]

    acr, caps, emph, bigr, trigr = Acc(), Acc(), Acc(), Acc(), Acc()
    lower_count: Counter = Counter()
    mid_cap: Counter = Counter()
    expansions: Dict[str, Counter] = defaultdict(Counter)

    for e in entries:
        if e["file"] in EXCLUDE_FILES:
            continue
        raw = e["source"]
        loc = e["file"].replace("source/scenes/", "")
        # acronym expansions from tooltip titles / "Full Name (ABC)"
        for m in TITLE_EXPANSION_RE.finditer(raw):
            expansions[m.group(2)][m.group(1).strip()] += 1
        txt = clean_for_mining(raw)
        for m in PAREN_EXPANSION_RE.finditer(txt):
            # accept only if the acronym letters occur in order among the phrase's letters
            # (rejects "Otto Braun (SPD)"; German acronyms like KPD still come from tooltip titles)
            letters = iter(re.sub(r"[^A-Za-z]", "", m.group(1)).upper())
            if all(ch in letters for ch in m.group(2)):
                expansions[m.group(2)][m.group(1).strip()] += 1
        for m in EMPH_RE.finditer(re.sub(r"\{!.*?!\}|\[\+.*?\+\]", " ", raw)):
            phrase = m.group(1).strip()
            if re.search(r"[A-Za-z]{3}", phrase) and not phrase.startswith(("if ", "not ")):
                emph.add(phrase, loc, raw, m.start(), m.end())
        for m in ACRONYM_RE.finditer(txt):
            if m.group(0) in {"I", "OK", "AM", "PM"}:
                continue
            acr.add(m.group(0), loc, txt, m.start(), m.end())
        for m in CAP_PHRASE_RE.finditer(txt):
            phrase = m.group(0).strip(" .-’'")
            toks = phrase.split()
            while toks and toks[0] in GENERIC_CAPS:
                toks = toks[1:]
            while toks and (toks[-1] in CONNECTORS or toks[-1] in GENERIC_CAPS):
                toks = toks[:-1]
            if not toks:
                continue
            phrase = " ".join(toks)
            if phrase.isupper() and len(phrase) <= 7:
                continue  # acronym handled separately
            if len(toks) == 1 and sentence_initial(txt, m.start() + (m.group(0).find(toks[0]))):
                continue  # single sentence-initial word: ambiguous
            caps.add(phrase, loc, txt, m.start(), m.end())
            if len(toks) == 1:
                mid_cap[phrase] += 1
        # lower-case occurrences (to tell proper nouns from sentence-capitalised common words)
        for w in re.findall(r"\b[a-zäöüß][a-zäöüß’'\-]{2,}\b", txt):
            lower_count[w] += 1
        # n-grams for policy terms
        words = re.findall(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß’'\-]*", txt)
        lw = [w.lower() for w in words]
        for n, store in ((2, bigr), (3, trigr)):
            for i in range(len(lw) - n + 1):
                g = lw[i : i + n]
                if g[0] in STOPWORDS or g[-1] in STOPWORDS or any(len(x) < 3 for x in (g[0], g[-1])):
                    continue
                if sum(1 for x in g if x in STOPWORDS) > 1:
                    continue
                term = " ".join(g)
                store.add(term, loc, " ".join(lw), 0, 0)

    mc = args.min_count
    out_acr: List[dict] = []
    for term, c in acr.count.most_common():
        if c < mc:
            continue
        exp = expansions.get(term)
        expansion = exp.most_common(1)[0][0] if exp else ""
        out_acr.append(make_entry(term, acr, "acronym", expansion))

    persons: List[dict] = []
    places: List[dict] = []
    orgs: List[dict] = []
    other: List[dict] = []
    seen = set()
    for term, c in caps.count.most_common():
        if c < mc or term in seen:
            continue
        toks = term.split()
        # reject common words capitalised at sentence starts
        if len(toks) == 1:
            lc = lower_count.get(term.lower(), 0)
            if lc >= max(2, c) and term not in PERSON_SEED and term not in PLACE_SEED and term not in SUGGEST:
                continue
        seen.add(term)
        last = toks[-1]
        if term in PERSON_SEED or (len(toks) >= 2 and toks[0] in FIRST_NAMES) or (len(toks) == 1 and last in PERSON_SEED):
            persons.append(make_entry(term, caps, "person"))
        elif term in PLACE_SEED or (len(toks) > 1 and toks[0] in PLACE_SEED and not any(t in ORG_KEYWORDS for t in toks)):
            places.append(make_entry(term, caps, "place"))
        elif (any(t in ORG_KEYWORDS for t in toks) and (len(toks) > 1 or term in SUGGEST)) or (term in SUGGEST and len(toks) > 1 and term[0].isupper()):
            orgs.append(make_entry(term, caps, "organization"))
        else:
            other.append(make_entry(term, caps, "proper_noun_unclassified"))

    works: List[dict] = []
    for term, c in emph.count.most_common():
        if c >= 1 and (c >= mc or term in SUGGEST):
            works.append(make_entry(term, emph, "emphasis_work_or_term"))

    # policy / institution terms
    policy: List[dict] = []
    for store, minc in ((trigr, 4), (bigr, 8)):
        for term, c in store.count.most_common():
            if c < minc:
                break
            toks = term.split()
            domain = any(t in POLICY_KEYWORDS for t in toks)
            if not domain:
                continue
            policy.append(make_entry(term, store, "policy_term"))
    # dedupe: drop bigrams fully contained in a retained trigram with equal-ish counts
    tri_terms = {e["term"]: e["count"] for e in policy if len(e["term"].split()) == 3}
    policy = [e for e in policy if len(e["term"].split()) == 3 or not any(
        e["term"] in t and tc >= 0.7 * e["count"] for t, tc in tri_terms.items())]
    policy.sort(key=lambda e: -e["count"])

    # cross-check SUGGEST terms that never made it through heuristics but occur in text
    present = {e["term"] for lst in (out_acr, persons, places, orgs, other, works, policy) for e in lst}
    blob_cache = " ".join(clean_for_mining(e["source"]) for e in entries if e["file"] not in EXCLUDE_FILES)
    missing_seed = []
    for term, sug in SUGGEST.items():
        if term in present or len(term) < 3:
            continue
        n = len(re.findall(rf"\b{re.escape(term)}\b", blob_cache))
        if n >= 1:
            missing_seed.append({"term": term, "kind": "seed_found", "count": n, "files": 0, "contexts": [],
                                 "expansion": "", "suggestion": sug, "target": "", "status": "draft", "note": ""})

    glossary = {
        "language": "zh-CN",
        "generated_by": "tools/i18n/extract_glossary.py",
        "how_to_use": "Review each entry. Put the final译名 in `target` and set status to 'locked'; "
                      "then copy locked entries to tools/i18n/glossary.json. `suggestion` is an AI draft, NOT authoritative.",
        "corpus": {
            "entries_scanned": sum(1 for e in entries if e["file"] not in EXCLUDE_FILES),
            "excluded_files": sorted(EXCLUDE_FILES),
            "min_count": mc,
        },
        "counts": {
            "acronyms": len(out_acr), "organizations": len(orgs), "persons": len(persons), "places": len(places),
            "works_and_publications": len(works), "policy_terms": len(policy),
            "unclassified_proper_nouns": len(other), "seed_terms_found": len(missing_seed),
        },
        "acronyms": out_acr,
        "organizations": orgs,
        "works_and_publications": works,
        "persons": persons,
        "places": places,
        "policy_terms": policy[:250],
        "unclassified_proper_nouns": other[:300],
        "seed_terms_found": missing_seed,
    }
    save_json(GLOSSARY_DRAFT, glossary)
    print("glossary_draft.json:", glossary["counts"])
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(I18N_DIR))
    raise SystemExit(main())
