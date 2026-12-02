"""Build the reading list for Japanese learners (learners/index.html).

Picks well-known works from the app's popularity data, downloads each text
from Aozora Bunko (1 request per second, cached outside the repo), measures
the plain text, and groups the works into levels by a fixed rule.

Run from anywhere with python3 -I:

    python3 -I tools/learner_reading_list.py \
        --catalog list_person_all_extended_utf8.csv \
        --discovery Discovery.json --lengths WorkLengths.json \
        --cache /tmp/aozora-cache --site .

Downloaded files are treated as untrusted data: zips are read in memory and
only the .txt member is decoded and parsed. Nothing is extracted to disk.
"""

import argparse
import csv
import gzip
import html
import io
import json
import math
import re
import sys
import time
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

TARGET_COUNT = 100
MIN_CHARS = 1000            # skip very short poems and songs
CHARS_PER_MINUTE = 300
LONG_MINUTES = 300          # marked "long" in the tables
USER_AGENT = "aozora-sokudoku-reading-list/1.0 (+https://aozora-sokudoku.github.io/)"
KANJIDIC_URL = "http://www.edrdg.org/kanjidic/kanjidic2.xml.gz"
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_TXT_BYTES = 30 * 1024 * 1024
APP_STORE_URL = "https://apps.apple.com/app/id6817681721?pt=129069314&ct=site-learners"

# Placeholder for a character Aozora writes as ※［＃「…」、…］ (a kanji outside JIS X 0208).
GAIJI_KANJI = ""

ORTHOGRAPHY_EN = {
    "新字新仮名": "Modern",
    "新字旧仮名": "Old kana",
    "旧字旧仮名": "Old kanji and kana",
    "旧字新仮名": "Old kanji",
}

# English titles under which these works are widely known (hand-kept, titles only).
ENGLISH_TITLES = {
    "000127": "Rashomon",
    "000301": "No Longer Human",
    "000789": "I Am a Cat",
    "000975": "Hojoki (An Account of My Hut)",
    "000773": "Kokoro",
    "000179": "In a Grove",
    "000832": "The Tosa Diary",
    "052396": "Musashi",
    "000752": "Botchan",
    "056642": "In Praise of Shadows",
    "001567": "Run, Melos!",
    "000092": "The Spider's Thread",
    "000456": "Night on the Galactic Railroad",
    "001565": "The Setting Sun",
    "001465": "The Crab Cannery Ship",
    "056846": "The Key",
    "000060": "Hell Screen",
    "000042": "The Nose",
    "000069": "Kappa",
    "056698": "The Makioka Sisters",
    "000776": "The Three-Cornered World (Kusamakura)",
    "000628": "Gon, the Little Fox",
    "043754": "The Restaurant of Many Orders",
    "000424": "Lemon",
    "057405": "The Black Lizard",
    "000470": "Gauche the Cellist",
    "001869": "Floating Clouds (Ukigumo)",
    "000775": "The Wayfarer",
    "002093": "Dogra Magra",
    "000799": "Ten Nights of Dreams",
    "000389": "Child's Play (Takekurabe)",
    "004803": "The Wind Has Risen",
    "002577": "The Peony Lantern",
    "050659": "The Bells of Nagasaki",
    "000791": "Nowaki",
    "056771": "Diary of a Mad Old Man",
    "000637": "Buying Mittens",
    "000794": "Sanshiro",
    "056648": "The Human Chair",
    "058093": "Naomi",
    "000522": "The Gold Demon",
    "000055": "Yam Gruel",
    "001502": "The Broken Commandment",
    "056143": "And Then",
    "000761": "The Poppy",
    "000624": "The Moon Over the Mountain",
    "046605": "Wild Pears (Yamanashi)",
    "047061": "An Encouragement of Learning",
    "002078": "The Dancing Girl",
    "000473": "The Nighthawk Star",
    "000427": "Under the Cherry Trees",
    "000462": "Matasaburo of the Wind",
    "000691": "The Boat on the River (Takasebune)",
    "045245": "The Boat on the River (Takasebune)",
    "000275": "Schoolgirl",
    "052504": "The Legends of Tono",
    "000816": "A Handful of Sand",
    "000466": "Ozbel and the Elephant",
    "043016": "The Handcart",
    "042618": "In the Forest, Under Cherries in Full Bloom",
    "042620": "Discourse on Decadence",
    "002381": "The Bottled Hell",
    "057228": "The Fiend with Twenty Faces",
    "056866": "A Portrait of Shunkin",
    "000170": "Tu Tze-chun",
    "043015": "Tu Tze-chun",
    "056650": "The Case of the Murder on D. Hill",
    "000019": "The Life of a Stupid Man",
    "000772": "My Individualism",
    "000098": "Tangerines",
    "005016": "The Tale of Genji",
    "001504": "Before the Dawn",
    "002253": "Villon's Wife",
    "001924": "The Life of Budori Gusuko",
    "052410": "Romance of the Three Kingdoms",
    "001669": "The Quilt",
    "000360": "The Surgery Room",
    "056641": "The Tattooer",
    "054372": "The Red Candle and the Mermaid",
    "000496": "Beyond the Pale of Vengeance",
    "000695": "Vita Sexualis",
    "000307": "Otogizoshi",
    "043752": "Wildcat and the Acorns",
    "056645": "The Traveler with the Pasted Rag Picture",
    "042376": "Cherry Leaves and the Whistler",
    "000258": "Good-Bye",
    "002285": "Tokatonton",
    "051732": "Kojiki",
    "000689": "Sansho the Bailiff",
    "000158": "The Words of the Dwarf",
    "002282": "Tsugaru",
    "000308": "Cherries",
    "000040": "Cogwheels",
    "000211": "A Bunch of Grapes",
    "000100": "Momotaro",
    "018376": "Momotaro",
    "001058": "Spring and Asura",
    "046669": "Chieko's Sky",
    "000859": "Howling at the Moon",
    "000228": "The Letter in the Cement Barrel",
    "000270": "One Hundred Views of Mount Fuji",
    "000894": "Poems of the Goat",
    "001746": "And Then",
}


def log(*args):
    print(*args, file=sys.stderr)


# ---------------------------------------------------------------- catalog

def load_catalog(path):
    works = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            wid = r["作品ID"]
            w = works.get(wid)
            if w is None:
                w = works[wid] = {
                    "id": wid,
                    "title": r["作品名"],
                    "title_reading": r["作品名読み"],
                    "subtitle": r["副題"],
                    "ndc": r["分類番号"],
                    "orthography": r["文字遣い種別"],
                    "copyright": r["作品著作権フラグ"],
                    "card_url": r["図書カードURL"],
                    "text_url": r["テキストファイルURL"],
                    "people": [],
                }
            name = (r["姓"] + r["名"]).strip()
            romaji = " ".join(p.strip().capitalize() for p in (r["姓ローマ字"], r["名ローマ字"]) if p.strip())
            w["people"].append({
                "role": r["役割フラグ"],
                "name": name,
                "romaji": romaji,
                "died": r["没年月日"],
            })
    return works


def is_foreign_literature(ndc):
    # NDC 920-999 (with an optional K for children's books) is literature from outside Japan.
    return any(re.fullmatch(r"K?9[2-9]\d", code) for code in ndc.replace("NDC", "").split())


def is_poetry_only(ndc):
    # NDC 911 is poetry, tanka, and haiku; the sentence measure does not work for verse.
    codes = ndc.replace("NDC", "").split()
    return bool(codes) and all(re.fullmatch(r"K?911", code) for code in codes)


def pick_candidates(catalog, discovery, lengths, count):
    order = []
    for wid in discovery["rankings"]["world"] + discovery["popularity"]:
        if wid not in order:
            order.append(wid)

    groups = {}       # (title, authors) -> list of work ids, in popularity order
    group_order = []
    skipped = []
    for wid in order:
        w = catalog.get(wid)
        if w is None:
            skipped.append((wid, "not in catalog"))
            continue
        if w["copyright"] != "なし":
            skipped.append((wid, "under copyright"))
            continue
        if is_foreign_literature(w["ndc"]):
            skipped.append((wid, "foreign literature in translation"))
            continue
        if is_poetry_only(w["ndc"]):
            skipped.append((wid, "poetry"))
            continue
        if lengths.get(wid, 0) < MIN_CHARS:
            skipped.append((wid, f"shorter than {MIN_CHARS} characters"))
            continue
        if not w["text_url"].endswith(".zip"):
            skipped.append((wid, "no text zip"))
            continue
        authors = tuple(p["name"] for p in w["people"] if p["role"] == "著者")
        key = (w["title"], authors)
        if key not in groups:
            groups[key] = []
            group_order.append(key)
        groups[key].append(wid)

    rank = {"新字新仮名": 0, "新字旧仮名": 1, "旧字新仮名": 2, "旧字旧仮名": 3}
    picked = []
    for key in group_order[:count]:
        ids = groups[key]
        # Of several editions of one work, prefer the most modern spelling, then the more popular one.
        best = min(ids, key=lambda i: (rank.get(catalog[i]["orthography"], 9), ids.index(i)))
        picked.append(best)
    return picked, skipped


# ---------------------------------------------------------------- downloads

class Fetcher:
    def __init__(self, cache_dir):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.last = 0.0

    def get(self, url, name, max_bytes):
        path = self.cache_dir / name
        if path.exists():
            return path.read_bytes()
        wait = 1.0 - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        log("GET", url)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as res:
            data = res.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"{url}: larger than {max_bytes} bytes")
        path.write_bytes(data)
        return data


def load_joyo(fetcher):
    data = fetcher.get(KANJIDIC_URL, "kanjidic2.xml.gz", 10 * 1024 * 1024)
    text = gzip.decompress(data).decode("utf-8")
    joyo = set()
    for m in re.finditer(r"<literal>(.)</literal>(.*?)</character>", text, re.S):
        g = re.search(r"<grade>(\d+)</grade>", m.group(2))
        if g and 1 <= int(g.group(1)) <= 8:   # grades 1-6 and 8 are the Joyo kanji
            joyo.add(m.group(1))
    version = re.search(r"<date_of_creation>(.*?)</date_of_creation>", text)
    if len(joyo) != 2136:
        raise ValueError(f"expected 2136 Joyo kanji in KANJIDIC2, found {len(joyo)}")
    return joyo, version.group(1) if version else ""


def read_text(zip_bytes):
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        members = [i for i in z.infolist() if i.filename.lower().endswith(".txt")]
        if len(members) != 1:
            raise ValueError(f"expected one .txt in zip, found {[i.filename for i in z.infolist()]}")
        info = members[0]
        if info.file_size > MAX_TXT_BYTES:
            raise ValueError("text too large")
        raw = z.read(info)
    return raw.decode("cp932", errors="replace")


# ---------------------------------------------------------------- text

SEPARATOR = re.compile(r"^-{10,}\s*$")
GAIJI = re.compile(r"※［＃([^］]*)］")
ANNOTATION = re.compile(r"［＃[^］]*］")
RUBY = re.compile(r"《[^》]*》")


def body_lines(text):
    lines = text.replace("\r\n", "\n").split("\n")
    seps = [i for i, line in enumerate(lines[:80]) if SEPARATOR.match(line)]
    if len(seps) >= 2:
        start = seps[1] + 1
    else:
        start = next((i + 1 for i, line in enumerate(lines) if not line.strip()), 0)
    end = len(lines)
    for i in range(len(lines) - 1, start, -1):
        if lines[i].startswith("底本：") or lines[i].startswith("底本:"):
            end = i
            break
    return lines[start:end]


def clean_line(line):
    line = GAIJI.sub(lambda m: GAIJI_KANJI if m.group(1).startswith("「") else "", line)
    line = ANNOTATION.sub("", line)
    line = RUBY.sub("", line)
    return line.replace("｜", "")


def is_kanji(ch):
    o = ord(ch)
    return (0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF
            or 0x20000 <= o <= 0x3FFFF or ch == GAIJI_KANJI or ch == "々")


SENTENCE_END = re.compile(r"[。！？!?][」』）)]*")


def measure(text, joyo):
    lines = [clean_line(line) for line in body_lines(text)]
    chars = letters = kanji = kanji_checked = non_joyo = 0
    sentences = 0
    for line in lines:
        visible = "".join(ch for ch in line if not ch.isspace())
        if not visible:
            continue
        chars += len(visible)
        for ch in visible:
            if unicodedata.category(ch).startswith("L") or ch == GAIJI_KANJI:
                letters += 1
                if is_kanji(ch):
                    kanji += 1
                    if ch != "々":
                        kanji_checked += 1
                        if ch not in joyo:
                            non_joyo += 1
        # A sentence ends at 。！？ (with any closing brackets) or at the end of a line.
        parts = SENTENCE_END.split(visible)
        sentences += sum(1 for p in parts if any(unicodedata.category(c).startswith("L") for c in p))
    return {
        "chars": chars,
        "minutes": max(1, round(chars / CHARS_PER_MINUTE)),
        "kanji_pct": round(100 * kanji / letters, 1) if letters else 0.0,
        "non_joyo_pct": round(100 * non_joyo / kanji_checked, 1) if kanji_checked else 0.0,
        "sentence_len": round(chars / sentences, 1) if sentences else 0.0,
    }


# ---------------------------------------------------------------- levels

# A work in modern spelling gets one "hard sign" for each threshold it reaches.
KANJI_PCT_HARD = 30.0
NON_JOYO_PCT_HARD = 6.0
SENTENCE_LEN_HARD = 40.0

LEVELS = [
    (1, "Level 1", "Modern spelling, none of the three hard signs."),
    (2, "Level 2", "Modern spelling, one hard sign."),
    (3, "Level 3", "Modern spelling, two or three hard signs."),
    (4, "Older spelling", "Historical kana or old kanji forms, whatever the other numbers say."),
]


def hard_signs(w):
    return [name for name, hit in (
        ("kanji", w["kanji_pct"] >= KANJI_PCT_HARD),
        ("non_joyo", w["non_joyo_pct"] >= NON_JOYO_PCT_HARD),
        ("sentence", w["sentence_len"] >= SENTENCE_LEN_HARD),
    ) if hit]


def level_of(w):
    if w["orthography"] != "新字新仮名":
        return 4
    return {0: 1, 1: 2}.get(len(w["signs"]), 3)


def median(values):
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else round((v[n // 2 - 1] + v[n // 2]) / 2, 1)


# ---------------------------------------------------------------- page

def fmt_time(minutes):
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m} min" if m else f"{h} h"


def work_notes(w):
    notes = []
    translators = [p for p in w["people"] if p["role"] == "翻訳者"]
    authors = [p for p in w["people"] if p["role"] == "著者"]
    if translators:
        names = " and ".join(p["romaji"] or p["name"] for p in translators)
        notes.append(f"Modern Japanese version by {html.escape(names)}")
    else:
        # Authors who died before the Meiji era (1868) wrote in classical Japanese.
        years = [int(m.group()) for p in authors if (m := re.match(r"\d+", p["died"]))]
        if years and max(years) < 1868:
            notes.append("Classical Japanese")
    if w["minutes"] >= LONG_MINUTES:
        notes.append("Long")
    return notes


def render(works, site, kanjidic_date, medians):
    def link(w):
        page = site / "w" / w["id"] / "index.html"
        return f"../w/{w['id']}/" if page.exists() else w["card_url"]

    def person(w):
        authors = [p for p in w["people"] if p["role"] == "著者"]
        ja = "、".join(p["name"] for p in authors)
        en = ", ".join(p["romaji"] for p in authors if p["romaji"])
        return (f'<span lang="ja">{html.escape(ja)}</span>'
                + (f'<br><span class="muted">{html.escape(en)}</span>' if en else ""))

    def title(w):
        sub = re.sub(r"^\d+\s*", "", w["subtitle"]).replace("　", " ").strip()
        ja = w["title"] + (f" {sub}" if sub else "")
        lines = [f'<a href="{html.escape(link(w))}" lang="ja">{html.escape(ja)}</a>']
        extra = [f'<span lang="ja">{html.escape(w["title_reading"])}</span>']
        if ENGLISH_TITLES.get(w["id"]):
            extra.append(html.escape(ENGLISH_TITLES[w["id"]]))
        extra += work_notes(w)
        lines.append(f'<span class="muted">{" · ".join(extra)}</span>')
        return "<br>".join(lines)

    sections = []
    for number, name, rule in LEVELS:
        rows = sorted((w for w in works if w["level"] == number), key=lambda w: (w["minutes"], w["id"]))
        body = "\n".join(
            "<tr>"
            f"<td>{title(w)}</td>"
            f"<td>{person(w)}</td>"
            f'<td class="num">{fmt_time(w["minutes"])}</td>'
            f'<td class="num">{w["kanji_pct"]:.1f}%</td>'
            f'<td class="num">{w["non_joyo_pct"]:.1f}%</td>'
            f'<td class="num">{w["sentence_len"]:.0f}</td>'
            f'<td>{ORTHOGRAPHY_EN.get(w["orthography"], w["orthography"])}</td>'
            "</tr>"
            for w in rows)
        sections.append(f"""<h2 id="level-{number}">{name} ({len(rows)} works)</h2>
<p class="muted">{rule}</p>
<div class="scroll"><table>
<thead><tr><th>Title</th><th>Author</th><th>Time</th><th>Kanji</th><th>Non-Jōyō</th><th>Sentence</th><th>Spelling</th></tr></thead>
<tbody>
{body}
</tbody>
</table></div>""")

    counts = {n: sum(1 for w in works if w["level"] == n) for n, _, _ in LEVELS}
    toc = " · ".join(f'<a href="#level-{n}">{name}</a> ({counts[n]})' for n, name, _ in LEVELS)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aozora Bunko reading list for Japanese learners, by difficulty</title>
<meta name="description" content="{len(works)} well-known works of Japanese literature from Aozora Bunko, measured for reading time, kanji, and sentence length, and grouped into four levels for learners.">
<link rel="canonical" href="https://aozora-sokudoku.github.io/learners/">
<meta property="og:type" content="article">
<meta property="og:title" content="Aozora Bunko reading list for Japanese learners, by difficulty">
<meta property="og:description" content="{len(works)} well-known Japanese books, free to read, grouped by kanji, rare kanji, sentence length, and spelling.">
<meta property="og:url" content="https://aozora-sokudoku.github.io/learners/">
<meta property="og:image" content="https://aozora-sokudoku.github.io/icon.png">
<meta name="twitter:card" content="summary">
<link rel="apple-touch-icon" href="../icon.png">
<link rel="stylesheet" href="../style.css">
<style>
main {{ max-width: 960px; }}
.scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.92rem; line-height: 1.5; }}
th, td {{ text-align: left; vertical-align: top; padding: 6px 8px; border-bottom: 1px solid color-mix(in srgb, var(--muted) 35%, transparent); }}
th {{ font-weight: 600; white-space: nowrap; }}
td.num, th:nth-child(n+3):nth-child(-n+6) {{ text-align: right; white-space: nowrap; }}
td .muted {{ font-size: 0.85rem; }}
</style>
</head>
<body>
<main>
<h1>Aozora Bunko reading list for Japanese learners</h1>
<p>These are {len(works)} well-known works of Japanese literature from <a href="https://www.aozora.gr.jp/">Aozora Bunko</a>, the free online library of books whose copyright has expired. I measured the text of each one and sorted them into four groups, so you can pick something you have a fair chance of finishing. Every title is free to read on Aozora Bunko.</p>
<p>I made these lists for <a href="{APP_STORE_URL}">Aozora RSVP</a>, my iPhone app for reading these books with furigana and dictionary lookup. You don't need the app to use them.</p>
<p>{toc}</p>

<h2>How the levels work</h2>
<p>This is a rough guide built from a few numbers, not a JLPT level. It can't see vocabulary, grammar, dialect, or how hard the story is to follow. A short Level 3 story may be easier for you than a long Level 1 novel, so look at the time column too.</p>
<p>For each work I took the plain text from Aozora Bunko, removed the furigana, editor's notes, and the title and source information, and measured:</p>
<ul>
<li><strong>Time</strong>: characters ÷ {CHARS_PER_MINUTE}, as minutes at {CHARS_PER_MINUTE} characters per minute. Works of {fmt_time(LONG_MINUTES)} or more are marked Long.</li>
<li><strong>Kanji</strong>: the share of kanji among all letters (kanji, kana, and the few Latin letters). Punctuation is not counted.</li>
<li><strong>Non-Jōyō</strong>: the share of kanji that are not among the 2,136 Jōyō kanji, the official list of kanji for everyday use. Old kanji forms count as non-Jōyō.</li>
<li><strong>Sentence</strong>: the average number of characters per sentence. A sentence ends at 。, ！, or ？, or at the end of a line, so dialogue lines count as sentences.</li>
<li><strong>Spelling</strong>: from the Aozora Bunko catalog. Modern means modern kanji and modern kana (新字新仮名). Old kana means historical kana spelling such as いふ for いう (旧仮名). Old kanji means older kanji forms (旧字).</li>
</ul>
<p>A work in modern spelling gets one hard sign for each of these: kanji {KANJI_PCT_HARD:.0f}% or more, non-Jōyō kanji {NON_JOYO_PCT_HARD:.0f}% or more, and sentences of {SENTENCE_LEN_HARD:.0f} characters or more on average. No signs puts it in Level 1, one sign in Level 2, and two or three in Level 3. For comparison, the middle values for the modern-spelling works on this page are {medians["kanji_pct"]:.1f}% kanji, {medians["non_joyo_pct"]:.1f}% non-Jōyō, and {medians["sentence_len"]:.1f} characters per sentence. Works in older spelling go in their own group, because historical kana is a separate thing to learn whatever the other numbers say.</p>
<p>The works are the ones with Wikipedia articles in the most languages, followed by the most read works in Aozora Bunko's access ranking. Translations of foreign books, poetry collections, and pieces under {MIN_CHARS:,} characters are left out. When Aozora Bunko has more than one edition of a work, the one in the most modern spelling is used. Titles link to a page with the opening of the work when one exists on this site, and to the Aozora Bunko card page otherwise.</p>

{chr(10).join(sections)}

<p class="muted">The texts are from Aozora Bunko, typed and proofread by its volunteers. The Jōyō kanji list comes from <a href="https://www.edrdg.org/wiki/index.php/KANJIDIC_Project">KANJIDIC2</a> (EDRDG, CC BY-SA 4.0), version of {kanjidic_date}. This page is not affiliated with Aozora Bunko.</p>
<p><a href="../">Aozora RSVP</a> · <a href="../w/">All works</a></p>
<p class="muted">© 2026 yanma</p>
</main>
</body>
</html>
"""


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True, type=Path)
    ap.add_argument("--discovery", required=True, type=Path)
    ap.add_argument("--lengths", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--site", required=True, type=Path)
    args = ap.parse_args()

    catalog = load_catalog(args.catalog)
    discovery = json.loads(args.discovery.read_text(encoding="utf-8"))
    lengths = json.loads(args.lengths.read_text(encoding="utf-8"))["lengths"]
    picked, _ = pick_candidates(catalog, discovery, lengths, TARGET_COUNT)

    fetcher = Fetcher(args.cache)
    joyo, kanjidic_date = load_joyo(fetcher)
    texts = Fetcher(args.cache / "texts")

    works = []
    for wid in picked:
        w = catalog[wid]
        text = read_text(texts.get(w["text_url"], f"{wid}.zip", MAX_ZIP_BYTES))
        m = measure(text, joyo)
        works.append({**{k: w[k] for k in ("id", "title", "title_reading", "subtitle", "ndc",
                                           "orthography", "card_url", "people")},
                      **m, "app_length": lengths.get(wid)})
        log(wid, w["title"], m)

    for w in works:
        w["signs"] = hard_signs(w)
        w["level"] = level_of(w)
    modern = [w for w in works if w["orthography"] == "新字新仮名"]
    medians = {k: median([w[k] for w in modern]) for k in ("kanji_pct", "non_joyo_pct", "sentence_len")}

    data = {
        "kanjidic_date": kanjidic_date,
        "chars_per_minute": CHARS_PER_MINUTE,
        "thresholds": {"kanji_pct": KANJI_PCT_HARD, "non_joyo_pct": NON_JOYO_PCT_HARD,
                       "sentence_len": SENTENCE_LEN_HARD},
        "modern_medians": medians,
        "works": works,
    }
    out = args.site / "tools" / "learner_reading_list.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    page = args.site / "learners" / "index.html"
    page.parent.mkdir(exist_ok=True)
    page.write_text(render(works, args.site, kanjidic_date, medians), encoding="utf-8")
    log("wrote", out, "and", page)
    log({n: sum(1 for w in works if w["level"] == n) for n, _, _ in LEVELS}, medians)


if __name__ == "__main__":
    main()
