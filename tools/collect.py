#!/usr/bin/env python3
"""Collect competition results and write `comparisons.json` (format `oosst.comparisons.v1`).

Use:  python3 -I tools/collect.py <work folder> <first year> <last year> <output file>
      python3 -I tools/collect.py <work folder> update <file>

The first form makes the file from the start. The second form adds new results to the file.
The script reads the public result pages of the ISSF, one request each second.
It keeps each page in the work folder, so that a second run asks only for new pages.
The output holds scores only. It holds no names of athletes.
"""
import html.parser
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter
from datetime import date, timedelta

SITE = "https://www.issf-sports.org/competitions"
AGENT = "Mozilla/5.0 (compatible; results-reader)"

# The competition types to collect, with the text for the name of a result.
TYPES = {
    "OG": "Olympics",
    "WCH": "World Championships",
    "WCF": "World Cup Final",
    "WC": "World Cup",
    "ECH": "European Championships",
    "JWCH": "Junior World Championships",
}
DISCIPLINES = {
    "10m Air Pistol": "10m_air_pistol",
    "10m Air Rifle": "10m_air_rifle",
    "25m Pistol": "25m_pistol",
    "25m Rapid Fire Pistol": "25m_rapid_fire",
    "25m Standard Pistol": "25m_standard_pistol",
    "25m Centre Fire Pistol": "25m_center_fire_pistol",
    "50m Pistol": "50m_pistol",
    "50m Rifle Prone": "50m_rifle_prone",
    "50m Rifle 3 Positions": "50m_rifle_3p",
}
ORDER = list(DISCIPLINES.values())
# Event codes in the addresses of the pages: the present form and the form before 2022.
NEW_CODES = {
    "APM": "10m_air_pistol", "APW": "10m_air_pistol",
    "ARM": "10m_air_rifle", "ARW": "10m_air_rifle",
    "SPM": "25m_pistol", "SPW": "25m_pistol", "RFPM": "25m_rapid_fire",
    "STPM": "25m_standard_pistol", "STPW": "25m_standard_pistol", "STPO": "25m_standard_pistol",
    "CFPM": "25m_center_fire_pistol", "CFPW": "25m_center_fire_pistol", "CFPO": "25m_center_fire_pistol",
    "FPM": "50m_pistol", "FPW": "50m_pistol", "FPO": "50m_pistol",
    "RPRM": "50m_rifle_prone", "RPRW": "50m_rifle_prone",
    "R3PM": "50m_rifle_3p", "R3PW": "50m_rifle_3p",
}
OLD_CODES = {
    "AP60": "10m_air_pistol", "AP40": "10m_air_pistol", "AP60W": "10m_air_pistol",
    "AR60": "10m_air_rifle", "AR40": "10m_air_rifle", "AR60W": "10m_air_rifle",
    "SP": "25m_pistol", "SPM": "25m_pistol", "RFP": "25m_rapid_fire",
    "STP": "25m_standard_pistol", "STPW": "25m_standard_pistol", "CFP": "25m_center_fire_pistol",
    "FP": "50m_pistol", "FPW": "50m_pistol",
    "FR60PR": "50m_rifle_prone", "R60PR": "50m_rifle_prone", "STR60PR": "50m_rifle_prone",
    "FR3X40": "50m_rifle_3p", "R3X40": "50m_rifle_3p", "STR3X20": "50m_rifle_3p",
}
GROUPS = {
    "0": ("women", False), "1": ("men", False), "2": ("open", False),
    "3": ("women", True), "4": ("men", True), "5": ("open", True),
}
TARGETS = {"10m_air_pistol": "issf_10m_air_pistol", "10m_air_rifle": "issf_10m_air_rifle"}
DECIMAL = {"10m_air_rifle", "50m_rifle_prone"}
# Events with a final: the record of the qualification has its own code.
WITH_FINAL = {"10m_air_pistol", "10m_air_rifle", "25m_pistol", "25m_rapid_fire", "50m_rifle_3p"}
MIN_ATHLETES = 5
# An update reads a competition again until this number of days after its end, to get corrections.
SETTLED_DAYS = 60
NUMBER = re.compile(r"^(\d{1,4}(?:\.\d)?)(?:\s*-\s*\d+\s*x)?$")


def get(url, path):
    """The page as text, from the work folder when it is there."""
    if not os.path.exists(path):
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": AGENT})
                data = urllib.request.urlopen(request, timeout=60).read()
                break
            except OSError as error:
                print("retry", url, error, flush=True)
                time.sleep(5 * (attempt + 1))
        else:
            sys.exit(f"cannot read {url}")
        with open(path, "wb") as file:
            file.write(data)
        time.sleep(1)
    with open(path, encoding="utf-8", errors="replace") as file:
        page = file.read()
    parts = re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page)
    return "".join(json.loads(m[1]) for m in parts)


def values(text, key):
    """Each JSON value after `"key":` in the text."""
    decoder = json.JSONDecoder()
    for m in re.finditer(f'"{re.escape(key)}":', text):
        try:
            yield decoder.raw_decode(text, m.end())[0]
        except ValueError:
            pass


def classify(key):
    """(discipline, group, junior, stage) of a complete individual list, else None."""
    if re.fullmatch("[0-9a-f]{20,}", key):
        p = bytes.fromhex(key).decode("latin1").split(";")
        if len(p) < 10 or p[3] not in NEW_CODES or p[5] not in "QI" or p[6] != "I" or p[7:10] != ["1", "0", "0"]:
            return None
        return (NEW_CODES[p[3]], *GROUPS[p[4]], p[5])
    m = re.fullmatch(r"([QI])([0-5])0000_I_\d+\.\d+\.([A-Z0-9]+)\.0", key)
    code = m and (m[3] if m[3] in OLD_CODES else re.sub("J$", "", m[3]))
    return (OLD_CODES[code], *GROUPS[m[2]], m[1]) if m and code in OLD_CODES else None


class Tables(html.parser.HTMLParser):
    """The cells of all tables, row by row."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self.cell = ""
        elif tag == "br" and self.cell is not None:
            self.cell += " "

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append(" ".join(self.cell.split()))
            self.cell = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data


def tenths(cell):
    m = NUMBER.match(cell)
    return round(float(m[1]) * 10) if m else None


def one_row(cells):
    """(total, number of series) of an athlete with one row, or None."""
    v = []
    for c in cells:
        if (x := tenths(c)) is not None:
            v.append(x)
        elif c not in ("", "-"):
            break
    group = series = whole = done = 0
    for i, x in enumerate(v):
        if series >= 2 and x == group:  # the subtotal of a stage, or the total
            if (i + 1 < len(v) and x != whole + group) or (whole == 0 and any(r > x for r in v[i + 1:])):
                whole, done, group, series = whole + group, done + series, 0, 0
                continue
            if whole == 0:
                return x, series
        if (whole and series == 0 and x == whole) or (series and x == whole + group and done + series >= 2):
            return x, done + series
        group += x
        series += 1
    return None


def many_rows(rows, country):
    """(total, number of series) of an athlete with one row for each stage, or None."""
    series = total = 0
    last = []
    for r in rows:
        v = []
        for c in r[country + 1:]:
            if (x := tenths(c)) is not None:
                v.append(x)
            elif v and c:
                break
        n = next((n for n in range(2, len(v)) if sum(v[:n]) == v[n]), None)
        if n is None:
            return None
        series, total, last = series + n, total + v[n], v[n + 1:]
    return (total, series) if last and last[0] == total else None


def athletes(page):
    """[(rank, result or None)]. A result counts only when its series add up to the total."""
    tables = Tables()
    tables.feed("".join(re.findall(r"<table.*?</table>", page, flags=re.S)))
    found, current = [], None
    for r in tables.rows:
        # The country can be empty. Then the bib number shows that a new athlete starts.
        country = next(
            (k for k in (3, 4, 5) if k < len(r) and re.fullmatch("([A-Z]{3})?", r[k])
             and re.search("[^0-9x. -]", r[k - 1]) and (r[k] or r[k - 2].isdigit())), None)
        if country is not None:
            current = (r[country - 3], country, [r])
            found.append(current)
        elif current and len(r) > 4 and any(NUMBER.match(c) for c in r):
            first = next((k for k, c in enumerate(r) if c), 0)
            current[2].append([""] * max(0, current[1] + 1 - first) + r)
        elif len(r) < 2:
            current = None
    out = []
    for rank, country, rows in found:
        result = one_row(rows[0][country + 1:]) if len(rows) == 1 else many_rows(rows, country)
        if any(c in ("0", "0.0") for r in rows for c in r[4:]):
            result = None  # an empty series: the athlete did not finish
        out.append((rank, result))
    return out


def competitions(work, first, last):
    found = {}
    for year in range(last, first - 1, -1):
        page = get(f"{SITE}/results?view=cListYear&y={year}", f"{work}/y{year}.html")
        for entries in values(page, "competitions"):
            for c in entries:
                info = c.get("competitionInformation")
                if info and info["typeAcronym"] in TYPES and re.search("Rifle|Pistol", c.get("disciplines") or ""):
                    found[info["id"]] = info
    return found


def field(cid, info, key, kind, page):
    """The result of one list, or None with a line that says why."""
    discipline, group, junior, stage = kind
    ranked = [result for rank, result in athletes(page) if rank.isdigit()]
    good = [r for r in ranked if r]
    label = f"{cid} {info['name']} {discipline} {group}{' junior' if junior else ''}"
    if len(good) < MIN_ATHLETES:
        print("left out, complete scores:", len(good), label)
        return None
    series = Counter(n for _, n in good).most_common(1)[0][0]
    scores = sorted((t for t, n in good if n == series), reverse=True)
    decimal = any(s % 10 for s in scores)
    if decimal != (discipline in DECIMAL) or scores[0] > series * (1090 if decimal else 1000):
        print("left out, scores not plausible:", label)
        return None
    if len(scores) < len(ranked) - 1:
        print("athletes without a complete score:", len(ranked) - len(scores), label)
    city = re.sub(r" \d{4}$", "", " ".join(info["name"].split()))
    year = int(info["dateFrom"][:4])
    who = group if stage != "Q" else {"open": "open"}.get(group, group + "'s") + " qualification"
    ident = f"{discipline}_{group}{'_junior' if junior else ''}"
    return {
        "id": f"paris_2024_{ident}" if cid == 2728 else f"issf_{cid}_{ident}",
        "kind": "field",
        "discipline_id": discipline,
        **({"target_id": TARGETS[discipline]} if discipline in TARGETS else {}),
        "name": f"{city} {year} {TYPES[info['typeAcronym']]}, {'junior ' if junior else ''}{who}",
        "year": year,
        "shots": series * 10,
        "scoring": "decimal" if decimal else "integer",
        "scores_tenths": scores,
        "source": f"{SITE}/{cid}/results/{key}",
    }


def records(page):
    """The world and Olympic records of the qualification with 60 shots."""
    found = {}
    for m in re.finditer(r'\{"[^{}]*"eventTitle"[^{}]*\}', page):
        try:
            v = json.loads(m[0])
        except ValueError:
            continue
        title = re.fullmatch(r"(.+?) (Men|Women|Open)( Junior)?", v["eventTitle"])
        if not title or title[1] not in DISCIPLINES or v.get("isTeam") or not v.get("result"):
            continue
        discipline, group, junior = DISCIPLINES[title[1]], title[2].lower(), bool(title[3])
        final = discipline in WITH_FINAL and not (group == "men" and discipline == "25m_pistol")
        kinds = ({"QWR": "world", "QOR": "olympic", "QWRJ": "world"} if final
                 else {"WR": "world", "OR": "olympic", "WRJ": "world"})
        code, score = v.get("record"), round(v["result"] * 10)
        decimal = discipline in DECIMAL
        if code not in kinds or code.endswith("J") != junior or not 4000 <= score <= 60 * (109 if decimal else 100):
            continue
        ident = f"{kinds[code]}_record_{discipline}_{group}{'_junior' if junior else ''}"
        found.setdefault(ident, {
            "id": ident,
            "kind": "record",
            "discipline_id": discipline,
            **({"target_id": TARGETS[discipline]} if discipline in TARGETS else {}),
            "name": f"{'junior ' if junior else ''}{'Olympic' if kinds[code] == 'olympic' else 'world'} record, {group}",
            "year": int(v["date"][:4]),
            "shots": 60,
            "scoring": "decimal" if decimal else "integer",
            "scores_tenths": [score],
            "source": f"{SITE}/records",
        })
    return sorted(found.values(), key=lambda r: (
        ORDER.index(r["discipline_id"]), "junior" in r["id"], not r["id"].startswith("world"), r["id"]))


def write(path, results):
    """One line for each result, so that a change is easy to read in git."""
    head = {"schema": "oosst.comparisons.v1", "name": "ISSF results", "updated": date.today().isoformat()}
    lines = ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in results)
    with open(path, "w", encoding="utf-8") as file:
        file.write(json.dumps(head, ensure_ascii=False)[:-1] + ',"results":[\n' + lines + "\n]}\n")


def by_date(found):
    """The competitions, the latest first."""
    return sorted(found.items(), key=lambda x: (x[1]["dateFrom"], x[0]), reverse=True)


def competition(work, cid, info):
    """The results of all lists of a competition, by `id`."""
    page = get(f"{SITE}/{cid}/results", f"{work}/c{cid}.html")
    lists = {}
    for key in dict.fromkeys(re.findall(r'"href":"/competitions/\d+/results/([^"]+)"', page)):
        kind = classify(key)
        if not kind:
            continue
        name = re.sub(r"[^A-Za-z0-9_.]", "-", key)
        result = field(cid, info, key, kind, get(f"{SITE}/{cid}/results/{key}", f"{work}/{cid}_{name}.html"))
        # The same event can have two lists: keep the longer one.
        if result and len(result["scores_tenths"]) > len(lists.get(result["id"], {"scores_tenths": []})["scores_tenths"]):
            lists[result["id"]] = result
    return dict(sorted(lists.items(), key=lambda x: (ORDER.index(x[1]["discipline_id"]), "junior" in x[0], x[0])))


def update(work, path):
    """Add new results to the file. A result in the file can change, but it is never removed."""
    with open(path, encoding="utf-8") as file:
        old = {r["id"]: r for r in json.load(file)["results"]}
    held = {int(m[1]) for r in old.values() if (m := re.search(r"/competitions/(\d+)/", r["source"]))}
    today = date.today()
    found = competitions(work, today.year - 1, today.year)
    best = {r["id"]: r for r in records(get(f"{SITE}/records", f"{work}/records.html"))}
    if not found or not best:
        sys.exit("no competitions or no records found: the pages of the site have possibly changed")
    settled = (today - timedelta(days=SETTLED_DAYS)).isoformat()
    fields = {}
    for cid, info in by_date(found):
        if cid in held and info["dateTo"][:10] < settled:
            continue
        print("read", cid, info["name"], flush=True)
        lists = competition(work, cid, info)
        if cid in held and not lists:
            sys.exit(f"no lists found for {cid}, but the file has some: the pages have possibly changed")
        fields.update(lists)
    for ident, r in fields.items():
        if ident in old and len(r["scores_tenths"]) < 0.8 * len(old[ident]["scores_tenths"]):
            sys.exit(f"{ident} has far fewer scores than before: compare the page with the file")
    new = {**best, **fields}
    # Records first, then the competitions of this run, then all other results in their present order.
    merged = {i: new.get(i, r) for i, r in old.items() if r["kind"] == "record"}
    merged.update(new)
    for ident, r in old.items():
        merged.setdefault(ident, r)
    merged = dict(sorted(merged.items(), key=lambda x: x[1]["kind"] != "record"))
    if merged == old:
        print("no new results")
        return
    for ident in merged:
        if merged[ident] != old.get(ident):
            print("changed" if ident in old else "new", ident)
    write(path, list(merged.values()))


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    if sys.argv[2] == "update":
        update(work, sys.argv[3])
        return
    first, last, output = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    found = competitions(work, first, last)
    fields = {}
    for cid, info in by_date(found):
        fields.update(competition(work, cid, info))
    best = records(get(f"{SITE}/records", f"{work}/records.html"))
    write(output, best + list(fields.values()))
    print(len(found), "competitions,", len(best), "records,", len(fields), "lists,",
          sum(len(r["scores_tenths"]) for r in fields.values()), "scores,", os.path.getsize(output), "bytes")


if __name__ == "__main__":
    main()
