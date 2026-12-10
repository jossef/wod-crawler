#!/usr/bin/env python3
"""Normalise crawler workouts and write the static site's data files.

  site/data/index.json          - [{date, id}] newest first, plus latest
  site/data/wods/<id>.json      - normalised workout with resolved equipment
  site/data/movements.json      - movement id -> {name, clip, similar, equipment}
  site/data/equipment.json      - equipment definitions
  site/data/version.json        - {data, app} content hashes; open pages poll it to update themselves
"""
import argparse
import datetime as dt
import glob
import json
import os

from common import CRAWLER_DIR, DATA_DIR, SITE_DATA_DIR, SITE_DIR, SITE_VIDEO_DIR, read_json, write_json
from humanize import plan_workout
from lexicon import MOVEMENT_BY_ID
from normalize import normalize_workout

EQUIPMENT = read_json(DATA_DIR / "equipment.json")
SITE_ANIM_DIR = SITE_DIR / "anim"


def needs(eq, mid):
    """Does movement `mid` call for this piece of gear? By lexicon tag, or listed by id in equipment.json."""
    return bool(set(MOVEMENT_BY_ID[mid]["tags"]) & set(eq.get("tags", []))) or mid in eq.get("ids", [])


def equipment_for(movement_ids):
    needed = []
    for eq in EQUIPMENT:
        hits = [mid for mid in movement_ids if needs(eq, mid)]
        if hits:
            needed.append({"id": eq["id"], "movements": hits})
    return needed


# Movements without their own demo: which animation to play (and what to hold), most used first.
#   anim: site/anim/<anim>.json ; exact: the motion is the real movement (not just "similar")
ANIM_OVERRIDES = {
    "run": {"anim": "proc-run", "exact": True},
    "shuttle-run": {"anim": "proc-run"},
    "sled-push": {"anim": "proc-run"},
    "echo-bike": {"anim": "proc-bike", "exact": True},
    "v-up": {"anim": "proc-v-up", "exact": True},
    "x-up": {"anim": "proc-v-up"},
    "tuck-up": {"anim": "proc-tuck-up", "exact": True},
    "plank": {"anim": "proc-plank", "exact": True},
    "hollow-hold": {"anim": "proc-hollow-hold", "exact": True},
    "hollow-rock": {"anim": "proc-hollow-rock", "exact": True},
    "russian-twist": {"anim": "proc-russian-twist", "exact": True},
    "mountain-climber": {"anim": "proc-mountain-climber", "exact": True},
    "bent-over-row": {"anim": "proc-bent-over-row", "exact": True},
    "pendlay-row": {"anim": "proc-bent-over-row", "exact": True},
    "jump-squat": {"anim": "the-air-squat"},
    "jumping-lunge": {"anim": "the-walking-lunge"},
    "ground-to-overhead": {"anim": "the-clean-and-jerk", "held": ["plate"]},
    "sandbag-clean": {"anim": "the-medicine-ball-clean", "held": ["sandbag"]},
    "goblet-squat": {"anim": "the-dumbbell-front-squat", "held": ["kettlebell"]},
    "russian-kettlebell-swing": {"anim": "the-kettlebell-swing"},
    "devil-press": {"anim": "the-burpee", "held": ["dumbbells"]},
    "bench-press": {"anim": "proc-bench-press", "exact": True},
    "ring-push-up": {"anim": "the-push-up"},
    "sandbag-carry": {"anim": "the-farmer-carry", "held": ["sandbag"]},
    "front-rack-carry": {"anim": "the-farmer-carry"},
}


# Too different from their closest demo to show it, even labelled "similar".
NO_SIMILAR_CLIP = {"devil-press"}


def _catalog():
    path = DATA_DIR / "crossfit_movements.json"
    return {m["slug"]: m for m in read_json(path)} if path.exists() else {}


CATALOG = _catalog()
AI_CLIPS = read_json(DATA_DIR / "ai_clips.json", {}) or {}
REJECTS = read_json(DATA_DIR / "clip_rejects.json", {}) or {}   # video review: {id: {clips: [slugs that show the wrong thing], why: [...]}}


def rejected(mid, slug):
    return slug in REJECTS.get(mid, {}).get("clips", [])


def movement_table():
    clips = {os.path.splitext(f)[0] for f in os.listdir(SITE_VIDEO_DIR)} if SITE_VIDEO_DIR.exists() else set()
    anims = {os.path.splitext(f)[0] for f in os.listdir(SITE_ANIM_DIR)} if SITE_ANIM_DIR.exists() else set()
    table = {}
    for mid, m in MOVEMENT_BY_ID.items():
        # Only accurate clips: the movement's own CrossFit video, a lexicon "similar" clip that passed the
        # video review, or an AI demo made for exactly this movement. Clips the review rejected
        # (data/clip_rejects.json) are never shown; the card shows "no video" until a replacement exists.
        clip, similar = None, False
        if m["video"] and m["video"] in clips:
            clip = m["video"]
        elif m["similar"] and m["similar"] in clips:
            clip = m["similar"]
        if clip and rejected(mid, clip):
            clip = None
        ov = ANIM_OVERRIDES.get(mid, {})
        ai = AI_CLIPS.get(mid, {}).get("clip", {}).get("slug")
        if ai in clips and not rejected(mid, ai) and (not clip or clip == m["similar"] or AI_CLIPS[mid].get("prefer")):
            clip = ai
        anim, anim_similar = None, False
        if ov.get("anim") in anims:
            anim, anim_similar = ov["anim"], not ov.get("exact", False)
        elif m["video"] in anims:
            anim = m["video"]
        elif m["similar"] in anims:
            anim, anim_similar = m["similar"], True
        eq = [e["id"] for e in EQUIPMENT if needs(e, m["id"])]
        entry = {"name": m["name"], "clip": f"videos/{clip}.mp4" if clip else None,
                 "similar": similar, "equipment": eq}
        src = CATALOG.get(clip) if clip else None
        if clip and clip.startswith("ai-"):
            entry["ai"] = True
        if src:   # the original crossfit.com demo this clip was cut from
            entry["source"] = {"name": src["name"], "url": src["url"], "youtube": src["youtube_id"]}
        if anim:
            entry["anim"] = anim
            if anim_similar:
                entry["animSimilar"] = True
            if ov.get("held"):
                entry["held"] = ov["held"]
        table[mid] = entry
    return table


def stamp_assets():
    """Cache-bust: tag every local js/css reference with a hash of the file's content (?v=abc123),
    so browsers never mix a fresh index.html with a stale app.js."""
    import hashlib
    import re

    def tag(path):
        return hashlib.sha1(path.read_bytes()).hexdigest()[:8]

    def restamp(doc, base):
        text = doc.read_text(encoding="utf-8")
        def sub(m):
            ref = m.group(2)
            target = (base / ref).resolve()
            return f"{m.group(1)}{ref}?v={tag(target)}{m.group(3)}" if target.is_file() else m.group(0)
        new = re.sub(r"""((?:src|href)=["']|from ["'])(\.{0,2}/?[\w./-]+\.(?:js|css))(?:\?v=\w+)?(["'])""", sub, text)
        if new != text:
            doc.write_text(new, encoding="utf-8")

    js = SITE_DIR / "js"
    for f in sorted(js.glob("*.js")):          # modules first (app.js imports flow.js) ...
        if f.name != "app.js":
            restamp(f, js)
    restamp(js / "app.js", js)
    restamp(SITE_DIR / "index.html", SITE_DIR)  # ... then the page that loads them


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=120, help="how many days of history to publish (0 = all)")
    args = ap.parse_args()

    paths = sorted(glob.glob(str(CRAWLER_DIR / "workouts" / "*.json")))
    if args.days:
        cutoff = (dt.date.today() - dt.timedelta(days=args.days)).isoformat()
        paths = [p for p in paths if os.path.basename(p)[:10] >= cutoff]

    wod_dir = SITE_DATA_DIR / "wods"
    wod_dir.mkdir(parents=True, exist_ok=True)
    keep = set()
    index = []
    for path in paths:
        wid = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        w = normalize_workout(raw)
        w["id"] = wid
        w["raw"] = raw.get("content", "")
        for t in w["tracks"]:
            ids = [mid for s in t["sections"] for ln in s["lines"] for mid in ln.get("movements", [])]
            t["equipment"] = equipment_for(list(dict.fromkeys(ids)))
        w["equipment"] = equipment_for(w["movements"])
        w["plan"] = plan_workout(w)
        del w["tracks"]
        w.pop("unmatched", None)
        write_json(wod_dir / f"{wid}.json", w, compact=True)
        keep.add(f"{wid}.json")
        index.append({"date": w["date"], "id": wid})

    for stale in set(os.listdir(wod_dir)) - keep:
        os.remove(wod_dir / stale)

    index.sort(key=lambda e: (e["date"], e["id"]), reverse=True)
    write_json(SITE_DATA_DIR / "index.json", {"latest": index[0]["id"] if index else None, "wods": index}, compact=True)
    write_json(SITE_DATA_DIR / "movements.json", movement_table(), compact=True)
    write_json(SITE_DATA_DIR / "equipment.json", EQUIPMENT, compact=True)
    print(f"published {len(index)} workouts -> {SITE_DATA_DIR}")


def write_version():
    """Written last: a hash of all published data and of the page itself. A running page polls this
    file; a new `data` hash re-renders in place, a new `app` hash reloads the page."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted(SITE_DATA_DIR.rglob("*.json")):
        if f.name != "version.json":
            h.update(f.relative_to(SITE_DATA_DIR).as_posix().encode()); h.update(f.read_bytes())
    app = hashlib.sha1((SITE_DIR / "index.html").read_bytes()).hexdigest()[:12]
    write_json(SITE_DATA_DIR / "version.json", {"data": h.hexdigest()[:12], "app": app}, compact=True)


if __name__ == "__main__":
    main()
    stamp_assets()
    write_version()
