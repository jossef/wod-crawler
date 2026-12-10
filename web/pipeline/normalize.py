#!/usr/bin/env python3
"""Deterministic WOD normaliser: raw crawler text -> structured workout.

Output shape (per workout):
{
  "date", "url", "image", "title",
  "tracks": [ { "name": "CrossFit W.O.D",
                "sections": [ { "title": "Metcon",
                                "lines": [ {"kind": "format", "text": "5 Rounds For Time"},
                                           {"kind": "movement", "text": "...raw...", "qty": "15/12", "unit": "cal",
                                            "load": "50/35 kg", "notes": "...", "movements": ["echo-bike"]} ] } ] } ],
  "movements": ["..."],     # unique movement ids across the workout
  "unmatched": ["..."]      # lines that look like exercise lines but matched nothing (for lexicon work)
}
"""
import re

from lexicon import MOVEMENT_BY_ID, MOVEMENTS, normalize_text

# ---------------------------------------------------------------- line classifiers

TRACK_RE = re.compile(
    r"^\s*(crossfit\s*(?:w\.?\s*o\.?\s*d\.?|endurance|strength|weightlifting|gymnastics|competitors?|kids|"
    r"teens|open prep|engine|conditioning|hyrox|scaled|masters)|hyrox|competitors?|weightlifting|gymnastics|"
    r"open gym|kids)\s*:?\s*$", re.I)

SECTION_NAMES = (r"strength|metcon|skill|skills|endurance|accessory|accessories|warm[\s-]?up|cool[\s-]?down|"
                 r"core|finisher|conditioning|gymnastics|mobility|benchmark|competitors?|bonus|engine|"
                 r"part\s*[a-z0-9]{1,2}|option\s*[a-z0-9]{1,2}|[a-e]\s*[.)]|[a-e]\s*[.)]\s*\w+|"
                 r"strength\s*(?:&|and)\s*skill|olympic lifting|lifting|weightlifting|power|hypertrophy|"
                 r"team wod|partner wod|recovery")
SECTION_RE = re.compile(rf"^\s*({SECTION_NAMES})\s*(?:\(([^)]*)\))?\s*(?::|-(?!\s*\d)|$)\s*(.*)$", re.I)

FORMAT_RE = re.compile(
    r"\b(amrap|emom|e\d+[:.]?\d*\s*x?\s*mom|e\d+mom|every\s|for\s+time|r\.?\s*f\.?\s*t|rounds?\b|super\s*-?sets?|"
    r"sets?\b|tabata|ladder|chipper|in\s+teams|teams?\s+of|partner|i[\s-]?go[\s-]?you[\s-]?go|running\s+clock|"
    r"time\s*cap|cap\b|min\s+on|sec\s+on|on\s*[\\/]|off\b|into\b|immediately|accumulat|build\s+up|"
    r"max\s+(?:reps|load|weight|distance|calories)|for\s+(?:max|load|quality|reps|distance|calories)|"
    r"interval|death\s+by|split\s+(?:however|as)|ascending|descending|alternating\s+rounds|"
    r"with\s+a\s+running|then\b|reach\s+as\s+far|between\s+sets|in\s+between|reps?\s+of\b|\bof\s*:?\s*$|"
    r"\bwork\b|\bfind\b|complex|\bpause\b|\brm\s*\d|\d\s*rm\b|practice|cash[\s-]?(?:in|out)|buy[\s-]?(?:in|out))", re.I)
SETS_PREFIX_RE = re.compile(r"^\s*(\d+\s*(?:sets?|rounds?)\s*(?:x|of)\s*)", re.I)

REST_RE = re.compile(r"^\s*\*?\s*(?:(?:min(?:ute)?\s*)?\d{1,2}\s*[-.)]+\s*)?(?:rest\b|\d[\d:]*\s*(?:min|sec|minutes?|seconds?)?\.?\s*rest\b)", re.I)

# a pure rep scheme / loading line: "5-5-3-3-3", "5x5", "6x3 @32X1", "21-15-9", "8-6-6-4-4 (Total)", "7 x 1+1+0 60-75%"
SCHEME_RE = re.compile(r"^[…\s\d\-x×+@%/.,():\\]*(?:\((?:total|each|per side|e/s)\)|@\s*\d{2,4}x?\d?|%|rm|reps?|sets?|total)?[…\s\d\-x×+@%/.,()]*$", re.I)

NAME_RE = re.compile(r"^\s*[\"“”']([^\"“”']{2,40})[\"“”']\s*$")
ENUM_RE = re.compile(r"^\s*(?:(\d{1,2})\s*\.?\s*\)|(\d{1,2})\s*\.(?=\s*\S)(?!\d)|([a-eA-E])\s*[.)]\s+|min(?:ute)?\s*(\d{1,2})\s*[-:.]\s*|(\d{1,2})\s+-\s+)")
LOAD_RE = re.compile(r"\(?\s*[#@]\s*((?:\d+\s*x\s*)?[\d.]+(?:\s*/\s*[\d.]+)*)\s*(kg|lbs?|kilos?|cm|%)?\s*\)?", re.I)
TEMPO_RE = re.compile(r"@\s*(\d{2}[\dx]{1,2})\b", re.I)
PAREN_RE = re.compile(r"\(([^)]*)\)")

TIME_QTY = re.compile(r"^\s*(\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?|\d+(?:\s*-\s*\d+)?)\s*(sec(?:ond)?s?|min(?:ute)?s?|\'\'|\")\b\.?", re.I)
DIST_QTY = re.compile(r"^\s*([\d,]+(?:\.\d+)?(?:\s*/\s*[\d,]+(?:\.\d+)?)?)\s*(m|km|meters?|mi|miles?)\b\.?(?:\s*[\\/]\s*(side|leg|arm))?", re.I)
CAL_QTY = re.compile(r"^\s*(\d+(?:\s*/\s*\d+)?)\s*(cals?|calories?|kcal)\b\.?", re.I)
REP_QTY = re.compile(r"^\s*(\d+(?:\s*[-/\\]\s*\d+)*\+?)\s*(?:reps?\b|x\b)?(?![:\d])", re.I)
MAX_QTY = re.compile(r"^\s*(max(?:imum)?|amrap)\b", re.I)
ANYWHERE_DIST = re.compile(r"(?<![\d#@/])([\d,]+(?:\s*/\s*[\d,]+)?)\s*(m|km)\b(?!\s*(?:on|off))", re.I)
ANYWHERE_CAL = re.compile(r"(?<![\d#@])(\d+(?:\s*/\s*\d+)?)\s*(cals?|calories?)\b", re.I)


def _clean_num(s):
    return re.sub(r"\s+", "", s).replace("\\", "/")


def parse_quantity(text):
    """Return (qty, unit, rest_of_text)."""
    for rx, unit in ((TIME_QTY, None), (DIST_QTY, None), (CAL_QTY, "cal"), (MAX_QTY, "max")):
        m = rx.match(text)
        if m:
            if rx is TIME_QTY:
                u = m.group(2).lower()
                unit = "sec" if u.startswith("s") or u in ("''", '"') else "min"
                qty = _clean_num(m.group(1))
            elif rx is DIST_QTY:
                u = m.group(2).lower()
                unit = "km" if u == "km" else "mi" if u.startswith("mi") else "m"
                qty = _clean_num(m.group(1))
                if m.group(3):
                    unit += "/" + m.group(3).lower()
            elif rx is MAX_QTY:
                qty, unit = "max", None
            else:
                qty = _clean_num(m.group(1))
            return qty, unit, text[m.end():]
    m = REP_QTY.match(text)
    if m and m.group(1):
        raw = m.group(1)
        qty = _clean_num(raw)
        unit = "reps/side" if "\\" in raw else "reps"
        return qty, unit, text[m.end():]
    return None, None, text


def match_movements(text):
    """Greedy, specificity-ordered matching over the normalised text. Returns ids in reading order."""
    norm = normalize_text(text)
    found = []
    taken = [False] * len(norm)
    for m in MOVEMENTS:
        for hit in m["regex"].finditer(norm):
            s, e = hit.span()
            if e <= s or any(taken[s:e]):
                continue
            for k in range(s, e):
                taken[k] = True
            found.append((s, m["id"]))
    found.sort()
    ids = []
    for _, mid in found:
        if mid not in ids:
            ids.append(mid)
    return ids


def classify(line):
    """Return a dict describing one non-empty line."""
    text = line.strip().strip("*•").strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"^-+\s*(?=\S)", "", text)            # "-1min Rest-" bullets
    text = re.sub(r"(?<=\S)\s*-+$", "", text).strip()   # trailing dash
    if not text or text in {"+", ".", "-", "…"}:
        return None
    if TRACK_RE.match(text) or (re.match(r"(?i)^cross\s*fi[a-z]?\b", text) and len(text.split()) <= 3
                                and not re.search(r"\d", text)):
        return {"kind": "track", "text": text.rstrip(":").strip()}
    m = SECTION_RE.match(text)
    if m:
        title = m.group(1).strip().rstrip(".)")
        return {"kind": "section", "text": title[:1].upper() + title[1:], "note": (m.group(2) or "").strip(),
                "rest": m.group(3).strip()}
    m = NAME_RE.match(text)
    if m:
        return {"kind": "name", "text": m.group(1).strip()}
    if REST_RE.match(text) and not match_movements(re.sub(r"(?i)\brest\b.*", "", text)):
        return {"kind": "rest", "text": text}

    slot = None
    em = ENUM_RE.match(text)
    if em:
        slot = next(g for g in em.groups() if g)
        body = text[em.end():].strip()
    else:
        body = text

    load = None
    tm = TEMPO_RE.search(body)                     # "@1211" / "@31X1" is a tempo, not a weight
    if tm and re.match(r"\s*(?:kg|lbs?|kilos?|cm|%)", body[tm.end():], re.I):
        tm = None
    scan = (body[:tm.start()] + " " + body[tm.end():]).strip() if tm else body
    lm = LOAD_RE.search(scan)
    if lm:
        load = _clean_num(lm.group(1)).replace("x", "×")
        unit = (lm.group(2) or "").lower()
        unit = "kg" if unit.startswith("kilo") else ("lb" if unit.startswith("lb") else unit)
        load = f"{load} {unit}".strip() if unit and unit != "%" else (load + "%" if unit == "%" else load)
        body_wo_load = (scan[:lm.start()] + " " + scan[lm.end():]).strip()
    else:
        body_wo_load = scan
    tempo = tm or TEMPO_RE.search(body_wo_load)

    movements = match_movements(body_wo_load)
    if movements:
        sets = SETS_PREFIX_RE.match(body_wo_load)   # "5 sets x 500/400m Row"
        qty, unit, rest = parse_quantity(body_wo_load[sets.end():] if sets else body_wo_load)
        if qty is None:  # "Run 400m", "Bike 30/24 cal", "Row 500/400m"
            dm = ANYWHERE_DIST.search(body_wo_load) or ANYWHERE_CAL.search(body_wo_load)
            if dm:
                qty = _clean_num(dm.group(1))
                unit = "cal" if dm.group(2).lower().startswith("cal") else dm.group(2).lower()
        elif unit in ("reps", "reps/side") and re.match(r"\s*(?:cals?|calories?)\b", rest, re.I):
            unit = "cal"
        notes = [p.strip() for p in PAREN_RE.findall(body_wo_load) if p.strip() and not LOAD_RE.fullmatch(p)]
        return {"kind": "movement", "text": text, "slot": slot, "qty": qty, "unit": unit, "load": load,
                "tempo": tempo.group(1).upper() if tempo else None, "notes": notes, "movements": movements}

    if SCHEME_RE.match(body) and re.search(r"\d", body):
        return {"kind": "scheme", "text": text}
    if FORMAT_RE.search(text):
        return {"kind": "format", "text": text.rstrip(":").strip()}
    return {"kind": "note", "text": text, "slot": slot}


# ---------------------------------------------------------------- workout structure

DEFAULT_TRACK = "CrossFit W.O.D"


def _canonical_track(name):
    n = re.sub(r"[^a-z]", "", name.lower())
    if n in ("crossfitwod", "crossfitw.o.d", "wod"):
        return DEFAULT_TRACK
    return name


def normalize_workout(raw):
    content = raw.get("content", "")
    tracks = []
    current_track = None
    current_section = None
    unmatched = []

    def ensure_track(name=DEFAULT_TRACK):
        nonlocal current_track, current_section
        if current_track is None:
            current_track = {"name": name, "sections": []}
            tracks.append(current_track)
            current_section = None
        return current_track

    def ensure_section(title=None):
        nonlocal current_section
        ensure_track()
        if current_section is None:
            current_section = {"title": title or "", "lines": []}
            current_track["sections"].append(current_section)
        return current_section

    for raw_line in content.split("\n"):
        if not raw_line.strip():
            continue
        item = classify(raw_line)
        if item is None:
            continue
        kind = item["kind"]
        if kind == "track":
            current_track = {"name": _canonical_track(item["text"]), "sections": []}
            tracks.append(current_track)
            current_section = None
            continue
        if kind == "section":
            ensure_track()
            current_section = {"title": item["text"], "lines": []}
            if item.get("note"):
                current_section["note"] = item["note"]
            current_track["sections"].append(current_section)
            if item["rest"]:  # "Strength: Overhead Squat 3-3-3"
                rest = classify(item["rest"])
                if rest and rest["kind"] not in ("track", "section"):
                    current_section["lines"].append(_compact(rest))
                    if rest["kind"] == "note":
                        unmatched.append(rest["text"])
            continue
        section = ensure_section()
        section["lines"].append(_compact(item))
        if kind == "note" and _looks_like_exercise(item["text"]):
            unmatched.append(item["text"])

    # Drop empty sections / tracks.
    for t in tracks:
        t["sections"] = [s for s in t["sections"] if s["lines"]]
    tracks = [t for t in tracks if t["sections"]]

    movement_ids = []
    for t in tracks:
        for s in t["sections"]:
            for ln in s["lines"]:
                for mid in ln.get("movements", []):
                    if mid not in movement_ids:
                        movement_ids.append(mid)

    return {
        "date": raw.get("date"),
        "url": raw.get("url"),
        "image": raw.get("image"),
        "tracks": tracks,
        "movements": movement_ids,
        "unmatched": unmatched,
    }


def _compact(item):
    return {k: v for k, v in item.items() if v not in (None, [], "")}


def _looks_like_exercise(text):
    """Heuristic for coverage reporting: a quantity followed by words."""
    return bool(re.match(r"^\s*(?:\d+\s*\.?\)\s*)?[\d,/\\:\-]+\s*(?:m|cals?|sec|min|kg)?\s+[A-Za-z]", text)) and \
        not FORMAT_RE.search(text)


def movement_info(mid):
    m = MOVEMENT_BY_ID[mid]
    return {k: m[k] for k in ("id", "name", "video", "similar", "tags")}
