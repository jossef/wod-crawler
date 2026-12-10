"""Plain-language workout plans: CrossFit shorthand -> sentences anyone understands + a playable flow.

Input: a normalised section (normalize.py).  Output per section:
{
  "title": "Workout", "subtitle": "Metcon",
  "blocks": [{
      "kind": "for_time" | "amrap" | "emom" | "intervals" | "sets" | "build" | "practice" | "list",
      "headline": "5 rounds, as fast as you can",
      "explain":  "Do the whole list from top to bottom - that's one round. ...",
      "chips":    ["≈ 15 min", "Score: time"],
      "items":    [{id, name, amount:{big,unit,women}, load:{men,women,note}, extras:[...], text}],
      "flow":     {...}   # consumed by the 3D player
  }]
}
Everything is deterministic regex work over the shapes found in 4,600 real workouts.
"""
import re

from lexicon import MOVEMENT_BY_ID

# ---------------------------------------------------------------- time helpers

def _secs(num, unit="min"):
    """'18:00' -> 1080, '2.5' min -> 150, '45' sec -> 45."""
    num = re.split(r"\s*[-–]\s*", num.strip())[0] or "0"   # ranges: "3-5" -> 3
    if ":" in num:
        m, s = num.split(":", 1)
        return int(m or 0) * 60 + int(s or 0)
    v = float(num.replace(",", "."))
    return int(round(v * (1 if unit.startswith("s") else 60)))


def fmt_dur(s):
    if s is None:
        return ""
    if s < 60:
        return f"{s} sec"
    m, r = divmod(s, 60)
    if r == 0:
        return f"{m} min"
    if r == 30:
        return f"{m}½ min"
    return f"{m}:{r:02d} min"


T = r"(\d{1,2}(?::\d{2})?(?:[.,]\d+)?)"          # 18 | 18:00 | 2.5
U = r"\s*(min(?:ute)?s?|mim|m(?![a-z])|sec(?:ond)?s?|s(?![a-z])|'|\")"


# ---------------------------------------------------------------- format parsing

def parse_format(text):
    """Return a dict describing a format line (or None if it's not one we understand)."""
    t = text.lower().replace("\\", "/").strip().rstrip(":").strip()
    t = re.sub(r"\s+", " ", t)
    f = {}
    if re.search(r"for max(?:imum)? reps?|for max\b|max reps", t):
        f["max_reps"] = True
    if re.search(r"\balt(?:\.|ernating)?\b", t):
        f["alternating"] = True
    if re.search(r"super\s*-?sets?", t):
        f["superset"] = True
    m = re.search(r"teams? of (\d+)|in (pairs)|partner", t)
    if m:
        f["team"] = int(m.group(1)) if m.group(1) else 2

    # connectors ("Into AMRAP:" continues the current block, it doesn't start a new one)
    if re.match(r"(immediately )?into\b|then\b|cash[- ]?out|cash[- ]?in|buy[- ]?in", t):
        f["kind"] = "into"
        if "amrap" in t or "max" in t:
            f["max_rest"] = True
        if "cash" in t or "buy" in t:
            f["cash"] = "in" if re.search(r"cash[- ]?in|buy[- ]?in", t) else "out"
        return f

    # time cap
    m = re.search(r"time ?cap:? ?" + T + r"\s*(min|sec)?", t)
    if m:
        f.update(kind="cap", cap=_secs(m.group(1), m.group(2) or "min"))
        return f

    # work/rest intervals: "02:00 min on/01:00 min off x 5 rounds", "03:00 min amrap/01:00 min rest x 4 rounds",
    # "30 sec work- 30 sec rest"
    m = re.search(T + U + r"\s*(?:on|work|amrap)\s*[/,-]?\s*" + T + U + r"\s*(?:off|rest)(?:\s*x\s*(\d+))?", t)
    if m:
        f.update(kind="intervals", work=_secs(m.group(1), m.group(2)), rest=_secs(m.group(3), m.group(4)))
        if m.group(5):
            f["rounds"] = int(m.group(5))
        if "amrap" in t:
            f["amrap"] = True
        return f

    # EMOM / E2MOM / every N for M
    m = re.search(r"\be\s?" + T + r"\s*x?\s*mom(?:\s*x\s*(\d+))?(?:\s*(?:for|in)\s*" + T + r"\s*min)?", t) \
        or re.search(r"\be" + T + r"\s*x\s*(\d+)\b()", t)
    if m:
        interval = _secs(m.group(1), "min")
        f.update(kind="emom", interval=interval)
        if m.group(2):
            f["rounds"] = int(m.group(2))
        elif m.lastindex and m.lastindex >= 3 and m.group(3):
            f["rounds"] = max(1, _secs(m.group(3), "min") // interval)
        return f
    m = re.search(r"every\s*" + T + U + r"\s*(?:for|x)\s*(\d+(?::\d{2})?(?:\.\d+)?)\s*(min|mim|sets?|rounds?)?", t)
    if m:
        interval = _secs(m.group(1), m.group(2))
        f.update(kind="emom", interval=interval)
        n = m.group(3)
        if m.group(4) and m.group(4).startswith(("set", "round")):
            f["rounds"] = int(float(n))
        else:
            f["rounds"] = max(1, _secs(n, "min") // interval)
        return f
    m = re.search(r"(?:" + T + U + r"\s*emom|emom\s*(?:for|in|of)?\s*" + T + U + r"?)", t)
    if m and "emom" in t:
        if m.group(1):
            dur = _secs(m.group(1), m.group(2))
        elif m.group(3):
            dur = _secs(m.group(3), m.group(4) or "min")
        else:
            dur = None
        f.update(kind="emom", interval=60)
        if dur:
            f["rounds"] = max(1, dur // 60)
        m2 = re.search(r"emom for (\d+) sets", t)
        if m2:
            f["rounds"] = int(m2.group(1))
        return f
    if re.search(r"\bemom\b", t):
        f.update(kind="emom", interval=60)
        m = re.search(r"(\d+)\s*sets", t)
        if m:
            f["rounds"] = int(m.group(1))
        return f

    # AMRAP
    if "amrap" in t:
        m = re.search(T + U + r"\s*amrap", t) or re.search(r"amrap\s*(?:in|of|for)?\s*" + T + U, t)
        f["kind"] = "amrap"
        if m:
            f["duration"] = _secs(m.group(1), m.group(2))
        if re.search(r"ascending|ladder", t):
            f["ladder"] = True
        return f

    # Tabata
    if "tabata" in t:
        f.update(kind="intervals", work=20, rest=10, rounds=8)
        return f

    # For time
    m = re.search(r"(\d+)\s*(?:rounds?\s*(?:for\s*time|ft)|r\.?\s*f\.?\s*t\.?)", t)
    if m:
        f.update(kind="for_time", rounds=int(m.group(1)))
        return f
    if re.search(r"\bfor time\b|\brft\b", t):
        f["kind"] = "for_time"
        m = re.search(r"(\d+)\s*rounds?", t)
        if m:
            f["rounds"] = int(m.group(1))
        return f

    # running clock / build up / find RM
    m = re.search(r"(?:on an? )?" + T + U + r"\s*(?:min\s*)?(?:running clock|build|find|to build|work to|to find)", t) \
        or re.search(r"running clock", t)
    if m or re.search(r"build(?:ing)? up|find (?:a )?(?:heavy|rm|\d+rm)|\brm\s?\d|\d\s?rm\b", t):
        f["kind"] = "build"
        mm = re.search(T + U, t)
        if mm:
            f["duration"] = _secs(mm.group(1), mm.group(2))
        rm = re.search(r"(?:rm\s?(\d+)|(\d+)\s?rm|(\d+)[- ]rep)", t)
        if rm:
            f["rm"] = int(next(g for g in rm.groups() if g))
        elif re.search(r"single|1 ?rep", t):
            f["rm"] = 1
        if "complex" in t:
            f["complex"] = True
        return f

    # practice
    m = re.search(T + U + r"\s*(?:to )?practi[cs]e|practi[cs]e.*?" + T + U, t)
    if m or "practice" in t or "work your skill" in t:
        f["kind"] = "practice"
        mm = re.search(T + U, t)
        if mm:
            f["duration"] = _secs(mm.group(1), mm.group(2))
        return f

    # sets / supersets / rounds
    m = re.search(r"(\d+)(?:\s*-\s*(\d+))?\s*super\s*-?sets?", t)
    if m:
        f.update(kind="sets", superset=True, sets=int(m.group(2) or m.group(1)))
        if m.group(2):
            f["sets_range"] = [int(m.group(1)), int(m.group(2))]
        return f
    m = re.search(r"(\d+)(?:\s*-\s*(\d+))?\s*sets?\b", t)
    if m:
        f.update(kind="sets", sets=int(m.group(2) or m.group(1)))
        if m.group(2):
            f["sets_range"] = [int(m.group(1)), int(m.group(2))]
        return f
    m = re.search(r"(\d+)\s*rounds?\b", t)
    if m:
        f.update(kind="rounds", rounds=int(m.group(1)))
        return f

    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*min rest between", t)
    if m:
        f.update(kind="rest_between", rest=_secs(m.group(2) or m.group(1)))
        return f
    if re.search(r"rest|between sets|after each", t):
        f["kind"] = "note"
        return f
    if re.search(r"(\d+)\s*sec(?:ond)?s? pause|pause", t):
        f["kind"] = "note"
        return f
    if "max" in f or f.get("team"):
        f.setdefault("kind", "note")
        return f
    return None


# ---------------------------------------------------------------- schemes

def parse_scheme(text):
    """'5-5-3-3-3' / '5x5' / '6x3 @31X1' / '7 x 1+1+0 60-75%' / '21-15-9' / '1-2-3-4...'"""
    t = text.lower().replace("×", "x").strip()
    s = {}
    m = re.search(r"@\s*(\d)(\d)([\dx])(\d)\b", t)
    if m:
        s["tempo"] = m.group(1) + m.group(2) + m.group(3).upper() + m.group(4)
        t = t[:m.start()] + t[m.end():]
    m = re.search(r"(\d+)\s*(?:-\s*(\d+))?\s*%", t)
    if m:
        s["percent"] = [int(m.group(1))] + ([int(m.group(2))] if m.group(2) else [])
        t = t[:m.start()] + t[m.end():]
    if "total" in t:
        s["total"] = True
    m = re.search(r"(\d+)\s*x\s*\(?\s*(\d+(?:\s*\+\s*\d+)+)\s*\)?", t)
    if m:
        s.update(sets=int(m.group(1)), complex=[int(x) for x in re.findall(r"\d+", m.group(2))])
        return s
    m = re.search(r"(\d+)\s*x\s*(\d+)\b", t)
    if m:
        s.update(sets=int(m.group(1)), reps=[int(m.group(2))] * int(m.group(1)))
        return s
    m = re.search(r"\(?\s*(\d+(?:\s*\+\s*\d+)+)\s*\)?", t)
    if m:
        s["complex"] = [int(x) for x in re.findall(r"\d+", m.group(1))]
        return s
    nums = re.findall(r"\d+", re.sub(r"[.…]+\s*$", "", t))
    if len(nums) >= 2 and re.fullmatch(r"[\s\d\-,]+", re.sub(r"[.…]+\s*$", "", t).replace("(", "").replace(")", "")):
        reps = [int(x) for x in nums]
        s["reps"] = reps
        s["open"] = bool(re.search(r"(\.\.|…)\s*$", text))
        if s["open"] and len(reps) >= 2:
            s["step"] = reps[1] - reps[0]
        return s
    return s or None


def tempo_text(tempo):
    d, p1, up, p2 = tempo
    upt = "explode up" if up == "X" else f"{up} sec up"
    return f"Tempo {d}-{p1}-{up}-{p2}: {d} sec down, {p1} sec pause at the bottom, {upt}, {p2} sec at the top"


def scheme_text(s):
    """Plain sentence for a strength / lifting scheme."""
    parts = []
    if s.get("complex"):
        sets = s.get("sets")
        reps = " + ".join(str(r) for r in s["complex"])
        parts.append(f"{sets} sets of the combo ({reps} reps, one move after another)" if sets
                     else f"Combo: {reps} reps, one move after another")
    elif s.get("reps") and s.get("open"):
        seq = ", ".join(map(str, s["reps"]))
        parts.append(f"Reps go {seq}… and keep climbing by {s.get('step', 1)} each round")
    elif s.get("reps"):
        reps = s["reps"]
        if len(set(reps)) == 1:
            parts.append(f"{len(reps)} sets of {reps[0]} reps")
        else:
            parts.append(f"{len(reps)} sets: {', '.join(map(str, reps))} reps")
            if reps == sorted(reps, reverse=True) and reps[0] != reps[-1]:
                parts.append("add weight as the reps go down")
    if s.get("total"):
        parts.append("reps are the total for both legs")
    if s.get("percent"):
        p = s["percent"]
        parts.append(f"at {p[0]}–{p[1]}% of your best single lift" if len(p) > 1 else f"at {p[0]}% of your best single lift")
    if s.get("tempo"):
        parts.append(tempo_text(s["tempo"]))
    return "; ".join(parts)


# ---------------------------------------------------------------- movement lines

PLAIN_NAMES = {
    "shoulder-to-overhead": "Barbell overhead (any style)",
    "ground-to-overhead": "Floor to overhead",
    "echo-bike": "Air bike",
    "hspu": "Handstand push-up",
    "knees-to-elbows": "Knees to elbows",
}


def _num(s):
    return s.replace(",", "")


def amount(line):
    q, u = line.get("qty"), line.get("unit")
    if not q:
        return None
    if q == "max":
        return {"big": "Max", "unit": "reps", "say": "as many reps as you can"}
    a = {}
    if u == "cal":
        men, _, women = q.partition("/")
        a = {"big": men, "unit": "cal", "say": f"{men} calories"}
        if women:
            a["women"] = women
            a["say"] += f" ({women} for women)"
    elif u in ("m", "km", "mi") or (u or "").startswith("m/"):
        men, _, women = _num(q).partition("/")
        unit = u.split("/")[0]
        a = {"big": men, "unit": unit, "say": f"{men} {'meters' if unit == 'm' else unit}"}
        if women:
            a["women"] = women
            a["say"] += f" ({women} for women)"
        if "/" in (u or ""):
            a["unit"] += " each side"
            a["say"] += " each side"
    elif u in ("sec", "min"):
        a = {"big": q.replace("00:", "0:") if u == "sec" else q, "unit": u,
             "say": f"{q} {'seconds' if u == 'sec' else 'minutes'}"}
        if ":" in q:
            secs = _secs(q.split("-")[0], u)
            a["big"] = fmt_dur(secs).replace(" sec", "").replace(" min", "")
            a["unit"] = "sec" if secs < 60 else "min"
            a["say"] = fmt_dur(secs)
    elif u == "reps/side":
        n = q.split("/")[0]
        a = {"big": n, "unit": "each side", "say": f"{n} each side"}
    else:
        if "-" in q and not q.startswith("1-2"):
            lo, _, hi = q.partition("-")
            a = {"big": f"{lo}–{hi}", "unit": "reps", "say": f"{lo} to {hi} reps"}
        elif "/" in q:
            men, _, women = q.partition("/")
            if men == women:            # "8/8" = 8 per side (legs/arms), not men/women
                a = {"big": men, "unit": "each side", "say": f"{men} each side"}
            else:
                a = {"big": men, "unit": "reps", "women": women, "say": f"{men} reps ({women} for women)"}
        else:
            n = q.rstrip("+")
            a = {"big": n, "unit": "rep" if n == "1" else "reps", "say": f"{q} rep" if n == "1" else f"{q} reps"}
    return a


def load(line):
    raw = line.get("load")
    if not raw:
        return None
    raw = re.sub(r"(?i)(\d)\s*[x×]\s*(?=\d)", r"\1×", raw)
    m = re.match(r"(?:(\d+)×)?([\d.]+)(?:/([\d.]+))?(?:/([\d.]+))?\s*(kg|lb|cm|%)?", raw)
    if not m:
        return {"say": raw}
    count, men, women, _, unit = m.groups()
    if women and float(women) > float(men):     # coach typo like "#30/43kg": the men's number is always the larger
        men, women = women, men
    unit = unit or ("cm" if re.search(r"box|jump|step", line.get("text", ""), re.I) else "kg")
    if unit == "%":
        return {"men": f"{men}%", "say": f"{men}% of your max"}
    lo = {"men": f"{men} {unit}"}
    if women:
        lo["women"] = f"{women} {unit}"
    if unit == "cm":
        lo["say"] = f"box {men} cm" + (f" ({women} cm for women)" if women else "")
        lo["what"] = "box"
    else:
        n = int(count) if count else None
        lo["count"] = n
        lead = f"{n} × " if n and n > 1 else ""
        lo["say"] = f"{lead}{men} {unit}" + (f" ({lead}{women} {unit} for women)" if women else "")
    return lo


def extras(text):
    t = text.lower()
    out = []
    if re.search(r"\balt(?:\.|ernating)?\b", t):
        out.append("alternate sides")
    if re.search(r"\bstrict\b", t):
        out.append("strict: no swing")
    if re.search(r"\(total\)", t):
        out.append("total for both sides")
    m = re.search(r"\b([rl])\s*$", t.strip())
    if m:
        out.append("right side" if m.group(1) == "r" else "left side")
    if re.search(r"\btempo\b", t):
        out.append("controlled tempo")
    if re.search(r"\bpaused?\b", t):
        out.append("pause at the bottom")
    if re.search(r"\bweighted\b", t):
        out.append("add weight")
    if re.search(r"from (?:the )?(?:floor|rack|blocks)", t):
        out.append(re.search(r"from (?:the )?(floor|rack|blocks)", t).group(0))
    return out


IMPL = {"db": "dumbbell", "kb": "kettlebell"}


def implements(text):
    """How many dumbbells/kettlebells the coach asks for: "2DB", "1 KB", "dual DB", "single kettlebell"."""
    t = text.lower()
    m = re.search(r"\b([12])\s*(db|kb)s?\b", t)
    if m:
        return int(m.group(1)), IMPL[m.group(2)]
    m = re.search(r"\b(dual|double|two|single|one)\s+(db|kb|dumbbell|kettlebell)s?\b", t)
    if m:
        what = IMPL.get(m.group(2), m.group(2))
        return (2 if m.group(1) in ("dual", "double", "two") else 1), what
    return None


def item(line):
    ids = line.get("movements", [])
    names = [PLAIN_NAMES.get(i, MOVEMENT_BY_ID[i]["name"]) for i in ids]
    it = {"ids": ids, "name": " + ".join(names), "text": line["text"]}
    a = amount(line)
    # "E03:00MOM-Including 00:00 Perform 50 Double Unders": an interrupt inside the piece —
    # the count is after "perform", the cadence before it
    every = re.search(r"\bE\s*(\d+(?::\d{2})?)\s*MOM\b", line["text"], re.I)
    perform = re.search(r"\bperform\s+(\d+)\b", line["text"], re.I)
    if not a and perform:
        n = perform.group(1)
        a = {"big": n, "unit": "rep" if n == "1" else "reps", "say": f"{n} reps"}
    if a:
        it["amount"] = a
    if every:
        v = every.group(1)
        secs = _secs(v) if ":" in v else int(v) * 60
        it["every"] = "Every " + fmt_dur(secs)
    lo = load(line)
    n_impl = implements(line["text"])
    if n_impl:
        n, what = n_impl
        if lo and lo.get("men") and lo.get("what") != "box":
            lo["count"] = n
            lo["say"] = f"{n} {what}s, " + lo["say"].replace(f"{n} × ", "") if n > 1 else lo["say"]
        elif not lo:
            lo = {"say": f"{n} {what}" + ("s" if n > 1 else ""), "count": n}
    if lo:
        it["load"] = lo
    ex = extras(line["text"])
    if line.get("tempo"):
        ex.append("tempo " + "-".join(line["tempo"]))
    if ex:
        it["extras"] = ex
    if line.get("slot"):
        it["slot"] = line["slot"]
    it["say"] = sentence(it)
    return it


def sentence(it):
    if it.get("amount", {}).get("big") == "Max":
        s = f"{it['name']}: as many reps as you can"
        return s + (f" with {it['load']['say']}" if it.get("load") else "")
    parts = []
    if it.get("amount"):
        parts.append(it["amount"]["say"])
    parts.append(it["name"].lower() if parts else it["name"])
    s = " ".join(parts)
    if it.get("load"):
        s += f" with {it['load']['say']}"
    if it.get("extras"):
        s += f" ({', '.join(it['extras'])})"
    return s[:1].upper() + s[1:]


# ---------------------------------------------------------------- blocks

SECTION_TITLES = {
    "metcon": ("Workout", "the main conditioning piece"),
    "strength": ("Strength", "heavy, controlled lifting"),
    "skill": ("Skill", "practice the technique"),
    "skills": ("Skill", "practice the technique"),
    "endurance": ("Endurance", "long, steady effort"),
    "accessory": ("Accessory", "extra strength work"),
    "warm up": ("Warm-up", ""), "warm-up": ("Warm-up", ""),
}
TRACK_TITLES = {
    "CrossFit W.O.D": "Class workout",
    "CrossFit Endurance": "Endurance",
    "CrossFit Strength": "Strength",
    "CrossFit Weightlifting": "Olympic lifting",
    "Hyrox": "Hyrox",
}


def track_title(name):
    return TRACK_TITLES.get(name, re.sub(r"(?i)^cross\s*fi\w*\s*", "", name) or name)


def section_title(title):
    key = (title or "").lower().strip()
    if key in SECTION_TITLES:
        return SECTION_TITLES[key][0], SECTION_TITLES[key][1]
    if not key:
        return "Workout", ""
    return title, ""


def new_block():
    return {"fmt": {}, "lines": [], "notes": [], "schemes": [], "name": None}


def split_blocks(section):
    """Group a section's lines into blocks: a format line after exercises starts a new block."""
    blocks = [new_block()]
    for ln in section["lines"]:
        b = blocks[-1]
        k = ln["kind"]
        if k == "format":
            f = parse_format(ln["text"])
            if f is None:
                b["notes"].append(ln["text"])
                continue
            kind = f.get("kind")
            if kind in ("note",):
                b["notes"].append(ln["text"])
                continue
            if kind == "cap":
                b["fmt"]["cap"] = f["cap"]
                continue
            if kind == "rest_between":
                b["fmt"]["rest_between"] = f["rest"]
                continue
            if kind == "into":
                b["lines"].append({"kind": "into", "text": ln["text"], "fmt": f})
                continue
            if b["lines"] and any(x["kind"] == "movement" for x in b["lines"]) and kind:
                b = new_block()
                blocks.append(b)
            # Merge consecutive format lines before any exercise, e.g. "10 Rounds:" then
            # "03:00 Min ON / 01:00 Min OFF:" -> intervals x10. A bare count carries over as rounds.
            prev = b["fmt"]
            if prev.get("kind") in ("rounds", "sets") and kind not in ("rounds", "sets"):
                f.setdefault("rounds", prev.get("rounds") or prev.get("sets"))
                b["fmt"] = {**prev, **f}
            elif prev.get("kind"):
                b["fmt"] = {**f, **prev}          # the first real format wins; keep extra flags
            else:
                b["fmt"] = {**prev, **f}
            b["fmt_text"] = (b.get("fmt_text", "") + " · " + ln["text"]).strip(" ·")
        elif k == "scheme":
            sc = parse_scheme(ln["text"])
            if sc:
                b["schemes"].append({"after": len(b["lines"]), "scheme": sc, "text": ln["text"]})
            else:
                b["notes"].append(ln["text"])
        elif k == "rest":
            b["lines"].append({"kind": "rest", "text": ln["text"]})
        elif k == "name":
            b["name"] = ln["text"]
        elif k == "movement":
            b["lines"].append(ln)
        else:
            b["notes"].append(ln["text"])
    return [b for b in blocks if b["lines"] or b["schemes"]]


def rest_secs(text):
    m = re.search(T + U, text.lower())
    return _secs(m.group(1), m.group(2)) if m else None


def board_scheme(sc):
    """Coach shorthand for a lifting scheme: 5×5, 5-5-3-3-3, 6 × (1+1+2), plus %/tempo tags."""
    if sc.get("complex"):
        combo = "+".join(map(str, sc["complex"]))
        t = f"{sc['sets']} × ({combo})" if sc.get("sets") else f"Combo {combo}"
    elif sc.get("reps") and sc.get("open"):
        t = "-".join(map(str, sc["reps"])) + "…"
    elif sc.get("reps"):
        reps = sc["reps"]
        t = f"{len(reps)}×{reps[0]}" if len(set(reps)) == 1 else "-".join(map(str, reps))
    else:
        return None, []
    tags = []
    if sc.get("percent"):
        pc = sc["percent"]
        tags.append(f"@ {pc[0]}–{pc[1]}%" if len(pc) > 1 else f"@ {pc[0]}%")
    if sc.get("tempo"):
        tags.append("tempo " + "-".join(map(str, sc["tempo"])))
    if sc.get("total"):
        tags.append("total both legs")
    return t, tags


def board_line(kind, f, headline, ladders, sc=None):
    """Whiteboard heading: what a coach writes above the list ("5 rounds for time", "Every 2 min × 8")."""
    if kind == "for_time":
        if ladders:
            s = ", ".join("-".join(map(str, l["scheme"]["reps"])) for l in ladders) + " for time"
        else:
            r = f.get("rounds") or 1
            s = f"{r} rounds for time" if r > 1 else "For time"
    elif kind == "amrap":
        s = f"AMRAP {fmt_dur(f['duration'])}" if f.get("duration") else "AMRAP"
    elif kind == "emom":
        iv, r = f.get("interval", 60), f.get("rounds")
        s = ("Every minute" if iv == 60 else f"Every {fmt_dur(iv)}") + (f" × {r}" if r else "")
    elif kind == "intervals":
        s = f"{f.get('rounds') or 1} rounds · {fmt_dur(f.get('work'))} on / {fmt_dur(f.get('rest'))} off"
    elif kind == "build":
        rm, d = f.get("rm"), f.get("duration")
        s = (f"Build to {rm}RM" if rm else "Build to heavy") + (f" in {fmt_dur(d)}" if d else "")
    elif kind == "practice":
        s = f"Practice {fmt_dur(f['duration'])}" if f.get("duration") else "Practice"
    else:
        s = headline
    tags = []
    if kind in ("sets", "rounds") and sc and not f.get("superset"):
        t, extra = board_scheme(sc)
        if t:
            s = t
            tags += extra
    if f.get("cap"):
        tags.append(f"cap {fmt_dur(f['cap'])}")
    if f.get("max_reps") and kind in ("emom", "rounds"):
        tags.append("max reps")
    if f.get("rest_between"):
        tags.append(f"rest {fmt_dur(f['rest_between'])}")
    if f.get("team"):
        tags.append(f"teams of {f['team']}")
    return {"title": s, "tags": tags}


def describe(block, section_kind):
    """Headline, explanation, chips and playable flow for one block."""
    f = block["fmt"]
    kind = f.get("kind")
    movers = [ln for ln in block["lines"] if ln["kind"] == "movement"]
    items = [item(ln) for ln in movers]
    slot = None          # "1.) row / 20 burpees / 2.) run ..." -> station 1 holds both moves
    for it in items:
        slot = it.get("slot", slot)
        if slot:
            it["slot"] = slot
    schemes = block["schemes"]
    ladders = [s for s in schemes if s["scheme"].get("reps") and not s["scheme"].get("sets")
               and len(s["scheme"]["reps"]) >= 2] if not any(m.get("amount") for m in items) else []
    ladder = ladders[0]["scheme"] if ladders else None
    # Each exercise follows the rep ladder written above it ("21-15-9 ... Immediately into: 9-6-3 ...").
    line_idx = [k for k, ln in enumerate(block["lines"]) if ln["kind"] == "movement"]
    item_ladder = []
    for k in line_idx:
        seg = 0
        for j, s in enumerate(ladders):
            if s["after"] <= k:
                seg = j
        item_ladder.append(seg)
    chips, explain, headline = [], [], ""
    flow = {"type": "list"}

    if not kind and items and all(i.get("amount", {}).get("unit") == "min" for i in items) \
            and (section_kind == "skill" or any(re.search(r"(?i)practi[cs]e", i["text"]) for i in items)):
        kind, f = "practice", {**f, "duration": sum(_secs(i["amount"]["big"], "min") for i in items)}
    elif not kind and re.search(r"(?i)build|running clock|\brm\b|\d ?rm", " ".join(i["text"] for i in items)):
        txt = " ".join(i["text"] for i in items)
        f = {**f, **(parse_format(txt) or {})}
        kind = f.get("kind") if f.get("kind") == "build" else "build"
    if not kind:
        if ladder and not ladder.get("open") and section_kind != "strength":
            kind = "for_time"              # "21-15-9 / thrusters / pull-ups" is a race, not sets
        elif schemes:
            kind = "sets"
        else:
            kind = "list"

    team = f.get("team")
    if kind == "for_time":
        r = f.get("rounds")
        if len(ladders) > 1:
            segs = []
            for j, s in enumerate(ladders):
                names = [items[i]["name"].lower() for i in range(len(items)) if item_ladder[i] == j]
                if names:
                    segs.append((s["scheme"]["reps"], names))
            headline = ", then ".join("-".join(map(str, reps)) for reps, _ in segs) + " — as fast as you can"
            for n, (reps, names) in enumerate(segs):
                lead = "First" if n == 0 else "Then go straight into"
                explain.append(f"{lead}: {', '.join(map(str, reps))} reps of {' and '.join(names)} "
                               f"(all exercises at {reps[0]}, then all at {reps[1]}, …).")
            explain.append("Stop the clock when you finish.")
            flow = {"type": "rounds", "segments": [reps for reps, _ in segs]}
        elif ladder and not ladder.get("open"):
            seq = "-".join(map(str, ladder["reps"]))
            headline = f"{seq} reps, as fast as you can"
            reps = ladder["reps"]
            if len(reps) <= 2:
                tail = ""
            elif reps == sorted(reps, reverse=True):
                tail = f", and so on down to {reps[-1]}"
            elif reps == sorted(reps):
                tail = f", and so on up to {reps[-1]}"
            else:
                tail = ", then " + ", ".join(map(str, reps[2:]))
            explain.append(f"Do {reps[0]} reps of every exercise, then {reps[1]} of each{tail}. "
                           "Stop the clock when you finish.")
            flow = {"type": "rounds", "rounds": len(ladder["reps"]), "reps": ladder["reps"]}
        elif r and r > 1:
            headline = f"{r} rounds, as fast as you can"
            explain.append(f"Go through the list top to bottom — that's one round. Do it {r} times in a row. "
                           "Rest only when you need to. Your score is your total time.")
            flow = {"type": "rounds", "rounds": r}
        else:
            headline = "Once through, as fast as you can"
            explain.append("Do every exercise in order, one time. Your score is your total time.")
            flow = {"type": "rounds", "rounds": 1}
        chips.append("Score: time")
    elif kind == "amrap":
        d = f.get("duration")
        headline = f"As many rounds as you can in {fmt_dur(d)}" if d else "As many rounds as you can"
        explain.append("Start a timer and cycle through the list again and again until time runs out. "
                       "Count how many rounds (plus extra reps) you finish — that's your score.")
        if f.get("ladder") or (ladder and ladder.get("open")):
            explain.append("The reps grow every round (follow the numbers shown).")
        flow = {"type": "amrap", "duration": d}
        chips.append(f"{fmt_dur(d)}" if d else "Timed")
        chips.append("Score: rounds")
    elif kind == "emom":
        iv, r = f.get("interval", 60), f.get("rounds")
        slots = sorted({it.get("slot") for it in items if it.get("slot")})
        every = "minute" if iv == 60 else fmt_dur(iv)
        total = iv * r if r else None
        headline = f"Every {every}" + (f", {r} times" if r else "") + (f" ({fmt_dur(total)})" if total else "")
        if slots:
            word = "minute" if iv == 60 else "block"
            stations = "; ".join(f"{word} {s}: " + " + ".join(i["name"].lower() for i in items if i.get("slot") == s)
                                 for s in slots)
            explain.append(f"Every {every} you do one station, then move to the next ({stations}). "
                           "Keep rotating until the time is up.")
        else:
            explain.append(f"Start the work at the top of every {every}. When you finish, rest until the next "
                           f"{every} starts.")
        if f.get("max_reps"):
            explain.append("Do as many reps as you can inside each window.")
        if f.get("superset") and len(items) > 1:
            explain.append("Inside each window, do the exercises back-to-back.")
        flow = {"type": "emom", "interval": iv, "rounds": r or 10, "slots": len(slots) or 0}
        if total:
            chips.append(fmt_dur(total))
        chips.append("Score: reps" if f.get("max_reps") else "Score: finish each window")
    elif kind == "intervals":
        w, rest, r = f.get("work"), f.get("rest"), f.get("rounds") or 1
        headline = f"{r} rounds: {fmt_dur(w)} work, {fmt_dur(rest)} rest"
        if f.get("amrap"):
            explain.append(f"In each {fmt_dur(w)} work window, cycle through the list as many times as you can. "
                           f"Then rest {fmt_dur(rest)}.")
        else:
            explain.append(f"Work for {fmt_dur(w)}, rest for {fmt_dur(rest)}. Repeat {r} times.")
        flow = {"type": "intervals", "work": w, "rest": rest, "rounds": r}
        chips.append(fmt_dur((w + rest) * r))
        chips.append("Score: reps")
    elif kind == "build":
        d = f.get("duration")
        rm = f.get("rm")
        target = "your heaviest single rep" if rm == 1 else (f"your heaviest set of {rm}" if rm else "a heavy weight")
        headline = f"Build up to {target}" + (f" in {fmt_dur(d)}" if d else "")
        if len(items) > 1:
            explain.append("The moves below are one combo: do them back-to-back, without putting the bar down.")
        explain.append(("You have " + fmt_dur(d) + ". " if d else "")
                       + "Start light and add weight every set until you reach " + target
                       + ". Rest as much as you need between sets.")
        flow = {"type": "sets", "sets": 5, "build": True, "duration": d}
        if d:
            chips.append(fmt_dur(d))
        chips.append("Score: weight")
    elif kind == "practice":
        d = f.get("duration")
        headline = f"{fmt_dur(d)} of practice" if d else "Practice"
        explain.append("No score — move slowly, focus on good technique.")
        flow = {"type": "practice", "duration": d}
        if d:
            chips.append(fmt_dur(d))
    elif kind in ("sets", "rounds"):
        n = f.get("sets") or f.get("rounds")
        sc = schemes[0]["scheme"] if schemes else None
        if f.get("superset"):
            headline = f"{n} supersets" if n else "Supersets"
            explain.append(f"Do the exercises back-to-back with no rest in between, then rest. Repeat {n} times."
                           if n else "Do the exercises back-to-back with no rest in between, then rest.")
            flow = {"type": "sets", "sets": n or 3}
        elif sc and sc.get("complex"):
            headline = scheme_text(sc)
            explain.append("A combo: do the moves one after another without putting the bar down. "
                           "Rest, then repeat.")
            flow = {"type": "complex", "sets": sc.get("sets") or n or 3, "reps": sc["complex"]}
        elif sc and sc.get("reps"):
            headline = scheme_text(sc)
            explain.append("Rest about 1–2 minutes between sets. Pick a weight you can lift with good form.")
            flow = {"type": "sets", "sets": len(sc["reps"]), "reps": sc["reps"]}
        elif kind == "rounds":
            headline = f"{n} rounds" + (", max reps" if f.get("max_reps") else "")
            if f.get("max_reps"):
                explain.append("Each exercise has a time window — do as many reps as you can in it, then move on. "
                               f"Go through the list {n} times. Your score is your total reps.")
            else:
                explain.append(f"Go through the list {n} times. Move at a steady pace.")
            flow = {"type": "rounds", "rounds": n}
        else:
            headline = f"{n} sets" if n else "Sets"
            explain.append(f"Do the list {n} times, resting as needed between sets." if n
                           else "Rest as needed between sets.")
            flow = {"type": "sets", "sets": n or 3}
        if f.get("rest_between"):
            chips.append(f"Rest {fmt_dur(f['rest_between'])} between sets")
        for s in schemes[1:] if (sc and (sc.get("reps") or sc.get("complex"))) else schemes:
            explain.append(scheme_text(s["scheme"]))
    else:
        headline = ""
        flow = {"type": "rounds", "rounds": 1}

    if team:
        explain.append(f"Team workout: in groups of {team}, split the work — only one person works at a time.")
        chips.append(f"Teams of {team}")
    if f.get("cap"):
        chips.append(f"Time limit {fmt_dur(f['cap'])}")
        flow["cap"] = f["cap"]

    # Connectors and rests inside the list ("Into AMRAP", "Rest 3 min")
    out_items, k = [], 0
    for ln in block["lines"]:
        if ln["kind"] == "movement":
            out_items.append(items[k])
            k += 1
        elif ln["kind"] == "into":
            cf = ln["fmt"]
            if cf.get("cash") == "in":
                txt = "Start with this (once):"
            elif cf.get("cash") == "out":
                txt = "Finish with this (once):"
            elif cf.get("max_rest"):
                txt = "Then, with the time left: as many as you can of"
            else:
                txt = "Then go straight into"
            out_items.append({"connector": txt})
        elif ln["kind"] == "rest":
            s = rest_secs(ln["text"])
            out_items.append({"rest": s, "say": f"Rest {fmt_dur(s)}" if s else "Rest"})
    for s in schemes:
        sc = s["scheme"]
        if sc.get("reps") and not any(sc is l["scheme"] for l in ladders) and kind not in ("sets", "rounds"):
            explain.append(scheme_text(sc))

    if ladder and kind != "for_time":
        for it in out_items:
            if "ids" in it and not it.get("amount"):
                it["amount"] = {"big": ladder["reps"][0], "unit": "reps", "say": "the reps shown"}
                it["ladder"] = ladder["reps"]
    if kind == "for_time" and ladder:
        k = 0
        for it in out_items:
            if "ids" in it:
                seg = item_ladder[k]
                k += 1
                if not it.get("amount"):
                    it["ladder"] = ladders[seg]["scheme"]["reps"]
                    it["seg"] = seg
                    it["amount"] = {"big": str(it["ladder"][0]), "unit": "reps", "say": "the reps shown"}

    notes = [n for n in block["notes"]]
    return {
        "kind": kind,
        "name": block["name"],
        "headline": headline,
        "board": board_line(kind, f, headline, ladders, schemes[0]["scheme"] if schemes else None),
        "explain": explain,
        "chips": chips,
        "items": out_items,
        "notes": notes,
        "source": block.get("fmt_text", ""),
        "flow": flow,
    }


def plan_section(section):
    title, sub = section_title(section.get("title", ""))
    key = (section.get("title") or "").lower()
    skind = "strength" if key in ("strength", "accessory") or key.startswith("part") else ("skill" if key.startswith("skill") else None)
    blocks = [describe(b, skind) for b in split_blocks(section)]
    return {"title": title, "subtitle": sub, "source_title": section.get("title", ""), "blocks": blocks}


def plan_workout(w):
    tracks = []
    for t in w["tracks"]:
        tracks.append({
            "name": t["name"],
            "title": track_title(t["name"]),
            "sections": [plan_section(s) for s in t["sections"]],
            "equipment": t.get("equipment", []),
        })
    return tracks
