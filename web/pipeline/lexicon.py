"""Deterministic movement lexicon for CrossFit WOD text.

`normalize_text()` canonicalises a raw line (lower-case, abbreviations expanded, plurals
singularised) and `MOVEMENTS` is an ordered list of (id, name, pattern, video, similar, tags).
Order matters: more specific movements come first; the matcher consumes the matched span so a
generic pattern cannot re-match it ("burpee pull up" wins over "pull up").

  video   - crossfit.com catalog slug demonstrating exactly this movement
  similar - catalog slug of the closest demo when there is no exact one (shown labelled "similar")
  tags    - drive the equipment rules in data/equipment.json
"""
import re

# ---------------------------------------------------------------- text normalisation

_JOIN = [  # applied on the lower-cased text before tokenising
    (r"\bpull[\s-]?ups?\b", "pull up"), (r"\bpush[\s-]?ups?\b", "push up"),
    (r"\bchin[\s-]?ups?\b", "chin up"), (r"\bsit[\s-]?ups?\b", "sit up"),
    (r"\bstep[\s-]?ups?\b", "step up"), (r"\bstep[\s-]?overs?\b", "step over"),
    (r"\btuck[\s-]?ups?\b", "tuck up"), (r"\bv[\s-]?ups?\b", "v up"), (r"\bx[\s-]?ups?\b", "x up"),
    (r"\bget[\s-]?ups?\b", "get up"), (r"\broll[\s-]?ups?\b", "roll up"),
    (r"\bmuscle[\s-]?ups?\b", "muscle up"), (r"\bwall[\s-]?balls?\b", "wall ball"),
    (r"\bwall[\s-]?walks?\b", "wall walk"), (r"\bwall[\s-]?climbs?\b", "wall walk"),
    (r"\bdouble[\s-]?unders?\b", "double under"), (r"\bsingle[\s-]?unders?\b", "single under"),
    (r"\bmed[\s-]?balls?\b", "medicine ball"), (r"\bab[\s-]?mat\b", "abmat"),
    (r"\bsand[\s-]?bags?\b", "sandbag"), (r"\bkettle[\s-]?bells?\b", "kettlebell"),
    (r"\bdumb[\s-]?bells?\b", "dumbbell"), (r"\bbar[\s-]?bells?\b", "barbell"),
    (r"\bdead[\s-]?lifts?\b", "deadlift"), (r"\bover[\s-]?head\b", "overhead"),
    (r"\bhand[\s-]?stands?\b", "handstand"), (r"\bdevil'?s?\b", "devil"),
    (r"\bsandbeg\b", "sandbag"), (r"\bcest\b", "chest"),
    (r"\bfarmer'?s?\b", "farmer"), (r"\bclean\s*&\s*jerks?\b", "clean and jerk"),
    (r"\bc\s*&\s*j\b", "clean and jerk"), (r"\bt\s*&\s*g\b", "tng"),
    (r"\bmountain[\s-]?climbers?\b", "mountain climber"), (r"\bmountian\b", "mountain"),
    # frequent typos in the source
    (r"\bdevill'?s?\b", "devil"), (r"\bwall+ ?balls?\b", "wall ball"), (r"\bpull?ul?ps\b", "pull up"),
    (r"\belbowz\b", "elbows"), (r"\bbod jumps?\b", "box jump"), (r"\bsquas\b", "squats"),
    (r"\bdeadlit\b", "deadlift"), (r"\bburpess\b", "burpees"), (r"\bjumping[\s-]?jacks?\b", "jumping jack"),
]

_ABBR = {
    "alt": "alternating", "altern": "alternating",
    "db": "dumbbell", "1db": "dumbbell", "2db": "dumbbell", "dbs": "dumbbell", "dumbell": "dumbbell",
    "kb": "kettlebell", "1kb": "kettlebell", "2kb": "kettlebell", "kbs": "kettlebell swing", "ktb": "kettlebell",
    "bb": "barbell", "oh": "overhead", "ohs": "overhead squat", "hs": "handstand",
    "hsw": "handstand walk", "hspu": "handstand push up", "hspus": "handstand push up", "hrpu": "hand release push up",
    "c2b": "chest to bar", "ctb": "chest to bar", "k2e": "knee to elbow", "kte": "knee to elbow",
    "t2b": "toe to bar", "ttb": "toe to bar", "t2r": "toe to ring",
    "stoh": "shoulder to overhead", "s2oh": "shoulder to overhead", "s2o": "shoulder to overhead",
    "gtoh": "ground to overhead", "g2oh": "ground to overhead", "g2o": "ground to overhead",
    "sdhp": "sumo deadlift high pull", "sdlhp": "sumo deadlift high pull",
    "rkbs": "russian kettlebell swing", "akbs": "american kettlebell swing",
    "mu": "muscle up", "mus": "muscle up", "bmu": "bar muscle up", "rmu": "ring muscle up",
    "dl": "deadlift", "rdl": "romanian deadlift", "sldl": "single leg deadlift",
    "sl": "single leg", "sa": "single arm", "du": "double under", "dus": "double under",
    "su": "single under", "tgu": "turkish get up", "btn": "behind the neck", "ghd": "ghd",
    "cal": "calorie", "cals": "calorie", "calories": "calorie", "mb": "medicine ball",
    "wb": "wall ball", "wbs": "wall ball", "bjo": "box jump over", "bbjo": "burpee box jump over",
    "pp": "push press", "pj": "push jerk", "hpc": "hang power clean", "hps": "hang power snatch",
    "pc": "power clean", "ps": "power snatch", "fs": "front squat", "bs": "back squat",
    "ohl": "overhead lunge", "hr": "hand release", "pullup": "pull up", "pushup": "push up",
    "situp": "sit up", "chinup": "chin up", "wallball": "wall ball", "wallballs": "wall ball",
    "doubleunders": "double under", "doubleunder": "double under", "wallwalk": "wall walk",
    "muscleup": "muscle up", "muscleups": "muscle up", "stepup": "step up", "medball": "medicine ball",
    "&": "and", "w": "with", "w/": "with", "aka": "",
}

# Words that end in "s" but must not be singularised.
_KEEP_S = {"press", "across", "cross", "plus", "abs", "glutes", "lats", "this", "is", "us", "as",
           "pass", "class", "bus", "less", "gas", "russ", "chess", "ss", "sets", "kilos", "minutes"}


def _singular(word):
    if len(word) <= 3 or word in _KEEP_S or word.endswith("ss"):
        return word
    if word.endswith("ches") or word.endswith("shes") or word.endswith("xes") or word.endswith("sses"):
        return word[:-2]
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("us"):
        return word[:-1]
    return word


def normalize_text(text):
    t = text.lower().replace("’", "'").replace("‘", "'").replace("´", "'")
    t = re.sub(r"[_]", " ", t)
    t = re.sub(r"\b((?:[a-z]\.)+[a-z])\b\.?", lambda m: m.group(1).replace(".", ""), t)  # g.t.o.h -> gtoh, d.u -> du
    for pat, rep in _JOIN:
        t = re.sub(pat, rep, t)
    t = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", t)          # toes-to-bar -> toes to bar
    t = re.sub(r"(?<=\d)(db|kb|bb)\b", r" \1", t)        # 2db -> 2 db
    # keep how many implements: "1DB" -> "single db", "2DB" / "dual DB" -> "double db" (they get different clips)
    t = re.sub(r"\b(?:1|single|one)\s+(db|kb|dumbbell|kettlebell)s?\b", r"single \1", t)
    t = re.sub(r"\b(?:2|double|two|dual)\s+(db|kb|dumbbell|kettlebell)s?\b", r"double \1", t)
    t = re.sub(r"[\"“”]", " ", t)
    tokens = re.findall(r"[a-z0-9']+|&|/|\\|[+]", t)
    out = []
    for tok in tokens:
        tok = tok.strip("'")
        if tok in _ABBR:
            rep = _ABBR[tok]
            if rep:
                out.extend(rep.split())
            continue
        out.append(_singular(tok))
    return " ".join(out)


# ---------------------------------------------------------------- movements
# (id, display name, regex over normalised text, video slug, similar slug, tags)

M = []


def mv(id_, name, pattern, video=None, similar=None, tags=()):
    M.append({"id": id_, "name": name, "pattern": pattern, "video": video, "similar": similar, "tags": list(tags)})


# --- rope / monostructural
mv("triple-under", "Triple-Unders", r"triple under", tags=["jump-rope"], similar="the-double-under")
mv("double-under", "Double-Unders", r"double under", video="the-double-under", tags=["jump-rope"])
mv("single-under", "Single-Unders", r"single under|jump rope|skipping", video="the-single-under", tags=["jump-rope"])
mv("legless-rope-climb", "Legless Rope Climb", r"legless rope climb|legless climb", video="the-legless-rope-climb", tags=["rope-climb", "hang"])
mv("l-sit-rope-climb", "L-Sit Rope Climb", r"l sit rope climb", video="the-l-sit-rope-climb", tags=["rope-climb", "hang"])
mv("rope-climb", "Rope Climb", r"rope climb|rope ascent|\brc\b", video="the-rope-climb-wrapping", tags=["rope-climb"])
mv("shuttle-run", "Shuttle Run", r"shuttle run|shuttle")
mv("sled-push", "Sled Push", r"sled push")
mv("sled-pull", "Sled Pull", r"sled (?:pull|drag)")
mv("swim", "Swim", r"\bswim")
mv("stairs", "Stairs", r"\bstair")

# --- burpee family (before burpee / pull up / box jump)
mv("burpee-box-jump-over", "Burpee Box Jump-Over", r"burpee box jump(?: over)?|burpee over (?:the )?box|bbjo",
   video="the-burpee-box-jump-over")
mv("burpee-pull-up", "Burpee Pull-Up", r"burpee (?:to )?(?:chest to bar )?pull up|burpee chin up", similar="the-burpee", tags=["hang"])
mv("burpee-muscle-up", "Burpee Muscle-Up", r"burpee (?:bar |ring )?muscle up", similar="the-burpee", tags=["hang"])
mv("burpee-broad-jump", "Burpee Broad Jump", r"burpee broad jump", similar="the-burpee")
mv("burpee-over-bar", "Burpee Over the Bar", r"(?:lateral |bar facing |facing )?burpee (?:jump )?over (?:the )?(?:bar|barbell|db|dumbbell|kb|kettlebell|plate|rower|object|sandbag)|bar facing burpee",
   similar="the-burpee")
mv("burpee-to-target", "Burpee to Target", r"burpee (?:to|on) (?:target|plate)|target burpee", similar="the-burpee")
mv("dumbbell-burpee", "Dumbbell Burpee", r"dumbbell burpee", similar="the-burpee")
mv("inverted-burpee", "Inverted Burpee", r"inverted burpee", video="the-inverted-burpee")
mv("burpee", "Burpee", r"\bburpee\b", video="the-burpee")

# --- hanging / bar / rings (grips)
mv("ring-muscle-up-strict", "Strict Ring Muscle-Up", r"strict (?:ring )?muscle up", video="the-strict-muscle-up", tags=["hang"])
mv("bar-muscle-up-strict", "Strict Bar Muscle-Up", r"strict bar muscle up", video="the-strict-bar-muscle-up", tags=["hang"])
mv("bar-muscle-up", "Bar Muscle-Up", r"bar muscle up", video="the-kipping-bar-muscle-up", tags=["hang"])
mv("ring-muscle-up", "Ring Muscle-Up", r"(?:ring )?muscle up", video="the-kipping-muscle-up", tags=["hang"])
mv("chest-to-bar-strict", "Strict Chest-to-Bar Pull-Up", r"strict chest to bar(?: pull up)?", video="the-strict-chest-to-bar-pull-up", tags=["hang"])
mv("chest-to-bar", "Chest-to-Bar Pull-Up", r"chest to bar(?: pull up)?|\bc2b\b", video="the-kipping-chest-to-bar-pull-up", tags=["hang"])
mv("butterfly-pull-up", "Butterfly Pull-Up", r"butterfly pull up", video="the-butterfly-pull-up", tags=["hang"])
mv("l-pull-up", "L Pull-Up", r"l pull up|l sit pull up", video="the-l-pull-up", tags=["hang"])
mv("strict-pull-up", "Strict Pull-Up", r"(?:strict|weighted|dead hang|negative|tempo|pause[d]?) pull up|pull up negative",
   video="the-strict-pull-up", tags=["hang"])
mv("chin-up", "Chin-Up", r"(?:strict |weighted )?chin up", similar="the-strict-pull-up", tags=["hang"])
mv("pull-up", "Pull-Up", r"(?:kipping )?pull up", video="the-kipping-pull-up", tags=["hang"])
mv("toes-to-ring", "Toes-to-Rings", r"toe to ring", video="the-strict-toes-to-rings", tags=["hang"])
mv("toes-to-bar-strict", "Strict Toes-to-Bar", r"strict toe to bar", video="the-strict-toes-to-bar", tags=["hang"])
mv("toes-to-bar", "Toes-to-Bar", r"(?:kipping )?toe to (?:the )?bar", video="the-kipping-toes-to-bar", tags=["hang"])
mv("knees-to-elbows", "Knees-to-Elbows", r"knee to elbow", video="the-strict-knees-to-elbow", tags=["hang"])
mv("hanging-knee-raise", "Hanging Knee Raise", r"(?:hanging )?knee raise|hanging leg raise|knee tuck(?! up)", similar="the-strict-knees-to-elbow", tags=["hang"])
mv("hanging-l-sit", "Hanging L-Sit", r"hanging l sit", video="the-hanging-l-sit", tags=["hang"])
mv("skin-the-cat", "Skin the Cat", r"skin the cat", video="skin-the-cat", tags=["hang"])
mv("dumbbell-pullover", "Dumbbell Pullover", r"(?:single )?dumbbell pull ?over")
mv("pull-over", "Pull-Over", r"pull over", video="the-pull-over", tags=["hang"])
mv("glide-kip", "Glide Kip", r"glide kip", video="the-glide-kip", tags=["hang"])
mv("kip-swing", "Kip Swing", r"kip(?:ping)? swing|beat swing|hollow (?:and )?arch swing|arch pull", similar="the-kipping-pull-up", tags=["hang"])
mv("dead-hang", "Dead Hang", r"dead hang|bar hang|\bhang hold\b", tags=["hang"])
mv("windshield-wiper", "Windshield Wiper", r"windshield wiper", video="the-windshield-wiper", tags=["hang"])
mv("ring-dip-strict", "Ring Dip", r"(?:strict |weighted )?ring dip", video="the-ring-dip")
mv("jerk-dip", "Jerk Dip", r"paus(?:e|ed|ing) dip|dip (?:and|&) drive|jerk dip", similar="the-push-jerk")
mv("dip", "Dip", r"(?:weighted |strict |bar |parallette )?dip\b", video="the-dip")
mv("ring-push-up", "Ring Push-Up", r"ring push up", video="the-ring-push-up")
mv("ring-row", "Ring Row", r"ring row|trx row|body row", video="the-ring-row")
mv("ring-support", "Ring Support Hold", r"ring support|support hold", similar="the-ring-dip")
mv("l-sit-rings", "L-Sit on Rings", r"ring l sit|l sit on (?:the )?ring", video="the-l-sit-on-rings")

# --- handstands
mv("hspu-deficit", "Deficit Handstand Push-Up", r"deficit (?:kipping )?handstand push up", video="the-kipping-deficit-handstand-push-up")
mv("hspu-strict", "Strict Handstand Push-Up", r"strict handstand push up", video="the-strict-handstand-push-up")
mv("hspu-freestanding", "Freestanding Handstand Push-Up", r"free ?standing handstand push up", video="the-freestanding-handstand-push-up")
mv("hspu-wall-facing", "Wall-Facing Handstand Push-Up", r"(?:wall facing|chest to wall) handstand push up", video="the-chest-to-wall-handstand-push-up")
mv("pike-push-up", "Pike Push-Up", r"(?:box )?pike push up", similar="handstand-push-up-variations")
mv("hspu", "Handstand Push-Up", r"(?:kipping )?handstand push up", video="the-kipping-handstand-push-up")
mv("handstand-walk", "Handstand Walk", r"handstand walk|\bhs walk\b", video="the-handstand-walk")
mv("wall-walk", "Wall Walk", r"wall walk", video="the-wall-walk")
mv("handstand-hold", "Handstand Hold", r"(?:chest to wall |wall facing |free ?standing )?handstand(?: hold| practice| work)?\b(?! push)",
   video="freestanding-handstand")
mv("handstand-shoulder-tap", "Handstand Shoulder Tap", r"handstand shoulder tap")

# --- push / core bodyweight
mv("hand-release-push-up", "Hand-Release Push-Up", r"hand release push up", similar="the-push-up")
mv("push-up", "Push-Up", r"(?:weighted |clapping |deficit |strict |diamond |knee |plyo )?push up", video="the-push-up")
mv("ghd-sit-up", "GHD Sit-Up", r"ghd sit up", video="the-ghd-sit-up")
mv("ghd-hip-back-extension", "GHD Hip & Back Extension", r"(?:ghd )?hip (?:and|&) back extension", video="the-ghd-hip-and-back-extension")
mv("ghd-hip-extension", "GHD Hip Extension", r"(?:ghd )?hip extension", video="the-ghd-hip-extension")
mv("back-extension", "Back Extension", r"(?:ghd )?back extension|\bghd\b(?! sit)", video="the-ghd-back-extension")
mv("abmat-sit-up", "AbMat Sit-Up", r"abmat sit up", video="the-abmat-sit-up")
mv("medicine-ball-sit-up", "Med-Ball Sit-Up", r"(?:medicine ball|plate|weighted)(?: overhead)? sit up", similar="the-abmat-sit-up")
mv("sit-up", "Sit-Up", r"sit up", similar="the-abmat-sit-up")
mv("v-up", "V-Up", r"\bv up")
mv("tuck-up", "Tuck-Up", r"tuck up")
mv("x-up", "X-Up", r"\bx up")
mv("hollow-rock", "Hollow Rock", r"hollow rock")
mv("hollow-hold", "Hollow Hold", r"hollow (?:body )?(?:hold|position)?")
mv("arch-hold", "Arch / Superman Hold", r"arch(?: body)? hold|superman")
mv("plank", "Plank", r"(?:side |weighted |1 ?arm |rkc )?plank")
mv("russian-twist", "Russian Twist", r"russian twist")
mv("mountain-climber", "Mountain Climber", r"mountain climber")
mv("roll-up", "Roll-Up", r"roll up")
mv("jackknife", "Jackknife", r"jack ?knife|pike up")
mv("l-sit", "L-Sit", r"(?:ring |box |bar |parallette )*l (?:sit|hold)", video="the-l-sit")
mv("side-crunch", "Side Crunch", r"(?:side |oblique )?crunch")
mv("shoulder-tap", "Shoulder Tap", r"shoulder tap")
mv("bear-crawl", "Bear Crawl", r"bear crawl")
mv("jumping-jack", "Jumping Jack", r"jumping jack")

# --- jumps / lunges / squats (bodyweight)
mv("box-jump-over", "Box Jump-Over", r"box jump over|jump over (?:the )?box", similar="the-box-jump")
mv("box-jump", "Box Jump", r"(?:high |seated )?box jump", video="the-box-jump")
mv("box-step-over", "Box Step-Over", r"(?:box )?step over", similar="the-box-step-up")
mv("box-step-up", "Box Step-Up", r"(?:weighted |goblet |dumbbell |kettlebell |negative |lateral )*(?:box )?step (?:up|down)",
   video="the-box-step-up")
mv("lateral-hop", "Lateral Hop", r"lateral (?:bar |line )?hop(?: over (?:the )?bar)?|bar hop")
mv("broad-jump", "Broad Jump", r"broad jump")
mv("jump-squat", "Jump Squat", r"(?:jump|jumping|squat) (?:squat|jump)|tuck jump")
mv("jumping-lunge", "Jumping Lunge", r"jump(?:ing)? lunge|lunge jump|split jump", tags=["lunge"])
mv("pistol", "Pistol", r"pistol|single leg squat|1 leg squat", video="the-single-leg-squat")

# --- weightlifting: snatch family (specific -> generic)
mv("snatch-balance", "Snatch Balance", r"snatch balance|drop snatch|heaving snatch balance", video="the-snatch-balance")
mv("sots-press", "Sots Press", r"sott?s? press", video="the-sots-press")
mv("muscle-snatch", "Muscle Snatch", r"muscle snatch", video="the-muscle-snatch")
mv("snatch-pull", "Snatch Pull", r"snatch (?:high )?pull|snatch deadlift|snatch dl|snatch grip deadlift", similar="the-snatch")
mv("dumbbell-squat-snatch", "Dumbbell Squat Snatch", r"dumbbell squat snatch", video="the-dumbbell-snatch")
mv("dumbbell-snatch", "Dumbbell Snatch", r"(?:alternating )?(?:single arm )?dumbbell (?:power |hang )?snatch", video="the-dumbbell-power-snatch")
mv("kettlebell-snatch", "Kettlebell Snatch", r"kettlebell snatch", video="the-kettlebell-snatch")
mv("split-snatch", "Split Snatch", r"split snatch", video="the-split-snatch")
mv("hang-power-snatch", "Hang Power Snatch", r"(?:high )?hang(?:ing)? power snatch", video="the-hang-power-snatch")
mv("hang-squat-snatch", "Hang Squat Snatch", r"(?:high )?hang(?:ing)? (?:squat )?snatch", video="the-hang-snatch")
mv("power-snatch", "Power Snatch", r"power snatch", video="the-power-snatch")
mv("squat-snatch", "Squat Snatch", r"(?:squat |full |pausing |paused |below the knee |\d position )?snatch", video="the-snatch")

# --- clean & jerk family
mv("power-clean-split-jerk", "Power Clean & Split Jerk", r"power clean (?:and|\+) split jerk", video="the-power-clean-split-jerk")
mv("single-dumbbell-hang-clean-jerk", "Single-Dumbbell Hang Clean & Jerk", r"single dumbbell hang (?:power |squat )?clean (?:and |\+ )?(?:push |split )?jerk")
mv("dumbbell-hang-clean-jerk", "Dumbbell Hang Clean & Jerk", r"(?:double |alternating )?dumbbell hang (?:power |squat )?clean (?:and |\+ )?(?:push |split )?jerk")
mv("hang-clean-push-jerk", "Hang Clean & Push Jerk", r"hang (?:power |squat )?clean (?:and|\+) (?:push )?jerk", video="the-hang-clean-and-push-jerk")
mv("dumbbell-clean-jerk", "Dumbbell Clean & Jerk", r"dumbbell (?:hang )?(?:power )?clean (?:and|\+) (?:push |split )?(?:jerk|press)", similar="the-dumbbell-push-jerk")
mv("clean-and-push-jerk", "Clean & Push Jerk", r"(?:squat )?clean (?:and|\+) push jerk", video="the-squat-clean-and-push-jerk")
mv("clean-and-jerk", "Clean & Jerk", r"(?:squat |power )?clean (?:and|\+) (?:split )?jerk", video="the-clean-and-jerk")
mv("clean-pull", "Clean Pull", r"clean (?:high )?pull|clean deadlift|clean dl", similar="the-deadlift")
mv("medicine-ball-clean", "Med-Ball Clean", r"medicine ball clean", video="the-medicine-ball-clean")
mv("sandbag-clean", "Sandbag Clean", r"sandbag clean|sandbag to shoulder|sandbag over (?:the )?shoulder|sandbag (?:over|ots)|bag over shoulder")
mv("dumbbell-hang-power-clean", "Dumbbell Hang Power Clean", r"dumbbell hang power clean", video="the-dumbbell-hang-power-clean")
mv("dumbbell-hang-clean", "Dumbbell Hang Clean", r"dumbbell hang (?:squat )?clean", video="the-dumbbell-hang-clean")
mv("dumbbell-power-clean", "Dumbbell Power Clean", r"dumbbell power clean", video="the-dumbbell-power-clean")
mv("dumbbell-clean", "Dumbbell Clean", r"dumbbell (?:squat )?clean", video="the-dumbbell-clean")
mv("kettlebell-clean", "Kettlebell Clean", r"kettlebell clean")
mv("split-clean", "Split Clean", r"split clean", video="the-split-clean")
mv("hang-power-clean", "Hang Power Clean", r"(?:high )?hang(?:ing)? power clean", video="the-hang-power-clean")
mv("hang-squat-clean", "Hang Squat Clean", r"(?:high )?hang(?:ing)? (?:squat )?clean", video="the-hang-squat-clean")
mv("power-clean", "Power Clean", r"(?:tng |touch and go )?power clean", video="the-power-clean")
mv("squat-clean", "Squat Clean", r"(?:squat |full |tng |touch and go |\d position )?clean\b", video="the-clean-2")
mv("dumbbell-split-jerk", "Single-Dumbbell Split Jerk", r"(?:single )?dumbbell split jerk")
mv("dumbbell-push-jerk", "Dumbbell Push Jerk", r"dumbbell (?:push |split )?jerk", video="the-dumbbell-push-jerk")
mv("split-jerk", "Split Jerk", r"split jerk", video="the-split-jerk")
mv("push-jerk", "Push Jerk", r"(?:behind the neck |btn |pausing |paused )?(?:push |power )?jerk|pausing dip", video="the-push-jerk")
mv("dumbbell-push-press", "Dumbbell Push Press", r"dumbbell push press", video="the-dumbbell-push-press")
mv("push-press", "Push Press", r"(?:behind the neck )?push press", video="the-push-press")
mv("shoulder-to-overhead", "Shoulder-to-Overhead", r"shoulder to overhead", similar="the-push-press")
mv("ground-to-overhead", "Ground-to-Overhead", r"ground to overhead|plate g2oh")
mv("z-press", "Z-Press", r"z press")
mv("kettlebell-press", "Half-Kneeling Kettlebell Press", r"(?:half kneeling |1 / 2 kneeling |seated |alternating )?(?:single arm )?(?:bottom up )?(?:single )?kettlebell (?:strict |shoulder |overhead )?press")
mv("dumbbell-strict-press", "Dumbbell Strict Press", r"(?:half kneeling |seated |alternating )?(?:single arm )?(?:dumbbell|kettlebell) (?:strict |shoulder |overhead )?press", similar="the-shoulder-press")
mv("strict-press", "Strict Press", r"(?:strict|shoulder|military|overhead|behind the neck) press|(?<=\d )press$|^press$", video="the-shoulder-press")
mv("bench-press", "Bench Press", r"(?:narrow grip |close grip |tempo |paused |dumbbell )?bench press|floor press", video="the-bench-press")

# --- squats / deadlifts / hinge
mv("dumbbell-thruster", "Dumbbell Thruster", r"(?:dumbbell|kettlebell) thruster", video="the-dumbbell-thruster")
mv("thruster", "Thruster", r"(?:cluster|thruster)", video="the-thruster")
mv("wall-ball", "Wall-Ball Shot", r"wall ball(?: shot)?", video="the-wall-ball")
mv("dumbbell-overhead-squat", "Dumbbell Overhead Squat", r"(?:single arm )?dumbbell overhead squat", video="the-dumbbell-overhead-squat")
mv("overhead-squat", "Overhead Squat", r"overhead squat|\bohs\b", video="the-overhead-squat")
mv("dumbbell-front-squat", "Dumbbell Front Squat", r"(?:dumbbell|kettlebell) front (?:rack )?squat", video="the-dumbbell-front-squat")
mv("front-squat", "Front Squat", r"(?:tempo |paused |pause |bounce )?front squat", video="the-front-squat")
mv("back-squat", "Back Squat", r"(?:tempo |paused |pause |box )?back squat", video="the-back-squat")
mv("zercher-squat", "Zercher Squat", r"zercher squat", video="the-zercher-squat")
mv("goblet-squat", "Goblet Squat", r"goblet squat", similar="the-dumbbell-front-squat")
mv("sandbag-squat", "Sandbag Squat", r"sandbag (?:front )?squat")
mv("bulgarian-split-squat", "Bulgarian Split Squat", r"bulgarian(?: split)?(?: squat)?|rear foot elevated split squat|split squat")
mv("cossack-squat", "Cossack Squat", r"cossack(?: squat)?")
mv("wall-sit", "Wall Sit", r"wall sit")
mv("air-squat", "Air Squat", r"(?:air |body ?weight )?squat\b", video="the-air-squat")
mv("sumo-deadlift-high-pull", "Sumo Deadlift High Pull", r"sumo deadlift high pull|\bsdhp\b", video="the-sumo-deadlift-high-pull")
mv("sumo-deadlift", "Sumo Deadlift", r"sumo deadlift|sumo deadlit", video="the-sumo-deadlift")
mv("romanian-deadlift", "Romanian Deadlift", r"romanian deadlift|stiff(?:ed)?[ -]?leg(?:ged)? deadlift", similar="the-deadlift")
mv("b-stance-deadlift", "B-Stance Deadlift", r"b ?stance (?:romanian )?(?:deadlift|rdl)|kickstand (?:deadlift|rdl)")
mv("single-leg-deadlift", "Single-Leg Deadlift", r"single leg(?:ged)? deadlift|single leg rdl")
mv("dumbbell-deadlift", "Dumbbell Deadlift", r"(?:dumbbell|kettlebell) deadlift|single arm (?:kettlebell )?deadlift", video="the-dumbbell-deadlift")
mv("deadlift", "Deadlift", r"(?:paused |pause |deficit |tempo |trap bar )?deadlift", video="the-deadlift")
mv("good-morning", "Good Morning", r"good morning", video="the-good-morning")
mv("hip-thrust", "Hip Thrust", r"hip thrust|glute bridge")
mv("russian-kettlebell-swing", "Russian Kettlebell Swing", r"russian (?:kettlebell )?swing", similar="the-kettlebell-swing")
mv("kettlebell-swing", "Kettlebell Swing", r"(?:american )?(?:kettlebell |dumbbell )?swing", video="the-kettlebell-swing")
mv("turkish-get-up", "Turkish Get-Up", r"turkish get up|get up", video="the-dumbbell-turkish-get-up")
mv("windmill", "Windmill", r"wind ?mill")
mv("devil-press-double", "Double-Dumbbell Devil's Press", r"double dumbbell devil press")
mv("devil-press", "Devil's Press", r"devil press")

# --- lunges (knee pads)
mv("single-dumbbell-overhead-lunge", "Single-Dumbbell Overhead Lunge", r"single dumbbell overhead (?:walking )?lunge", tags=["lunge"])
mv("dumbbell-overhead-lunge", "Dumbbell Overhead Lunge", r"(?:alternating )?(?:single arm )?(?:dumbbell|kettlebell) overhead (?:walking )?lunge",
   video="dumbbell-overhead-walking-lunge", tags=["lunge"])
mv("overhead-lunge", "Overhead Lunge", r"(?:plate |barbell |sandbag |medicine ball )?overhead (?:walking |reverse )?lunge", similar="dumbbell-overhead-walking-lunge", tags=["lunge"])
mv("dumbbell-front-rack-lunge", "Dumbbell Front-Rack Lunge", r"(?:dumbbell|kettlebell) (?:front rack )?(?:walking |reverse )?(?:front rack )?lunge",
   video="the-dumbbell-front-rack-lunge", tags=["lunge"])
mv("barbell-front-rack-lunge", "Barbell Front-Rack Lunge", r"(?:barbell )?front rack (?:walking |reverse )?lunge", video="barbell-front-rack-lunge", tags=["lunge"])
mv("back-rack-lunge", "Back-Rack Lunge", r"back rack (?:walking |reverse )?lunge|barbell (?:walking |reverse )?lunge", similar="the-walking-lunge", tags=["lunge"])
mv("goblet-lunge", "Goblet Lunge", r"goblet (?:walking |reverse |curtsy )?lunge", similar="the-walking-lunge", tags=["lunge"])
mv("sandbag-lunge", "Sandbag Lunge", r"sandbag (?:walking |bearhug |bear hug )?lunge", similar="the-walking-lunge", tags=["lunge"])
mv("walking-lunge", "Lunge", r"(?:alternating |walking |reverse |forward |lateral |curtsy |plate |medicine ball |weighted )*lunge(?: step)?", video="the-walking-lunge", tags=["lunge"])

# --- carries / implements / rows
mv("farmer-carry", "Farmer Carry", r"farmer (?:carry|walk|hold)|suitcase (?:carry|walk)", video="the-farmer-carry")
mv("front-rack-carry", "Front-Rack Carry", r"front rack (?:carry|walk|hold)")
mv("overhead-carry", "Overhead Carry", r"overhead (?:carry|walk|hold)|waiter (?:carry|walk)")
mv("sandbag-carry", "Sandbag Carry", r"sandbag (?:bearhug |bear hug |shoulder )?(?:carry|walk|hold)|bear ?hug (?:carry|walk|hold)")
mv("yoke-carry", "Yoke Carry", r"yoke")
mv("plate-pinch", "Plate Pinch Hold", r"pinch")
mv("sled", "Sled", r"\bsled\b")
mv("renegade-row", "Renegade Row", r"renegade row")
mv("pendlay-row", "Pendlay Row", r"pendlay row")
mv("gorilla-row", "Gorilla Row", r"gorilla row", similar="ai-bent-over-row")
mv("bird-dog-row", "Bird Dog Row", r"bird ?dog row")
mv("bent-over-row", "Bent-Over Row", r"(?:barbell |dumbbell |single arm |kettlebell )?bent over row|(?:dumbbell|kettlebell|single arm|barbell) row")
mv("slam-ball", "Slam Ball", r"(?:slam ball|ball slam|medicine ball slam)", video="the-slam-ball")
mv("medicine-ball-toss", "Med-Ball Toss", r"medicine ball (?:toss|throw|over shoulder)|ball over (?:the )?shoulder")
mv("hang-pull", "Hang Pull", r"(?:high )?hang pull", similar="the-sumo-deadlift-high-pull")
mv("dragon-flag", "Dragon Flag", r"dragon flag")
mv("reverse-fly", "Reverse Fly", r"reverse fl(?:y|ie)")
mv("floor-wiper", "Floor Wiper", r"floor wiper")
mv("side-flexion", "Side Bend", r"side (?:flexion|bend)")
mv("medicine-ball-pass", "Med-Ball Pass", r"medicine ball pass")
mv("roll-out", "Roll-Out", r"roll ?out")
mv("plate-push", "Plate Push", r"plate push")
mv("nordic-curl", "Nordic Curl", r"nordic(?: hamstring)? curl")
mv("curl", "Curl", r"\bcurl")
mv("tricep-extension", "Triceps Extension", r"tricep")
mv("lateral-raise", "Lateral Raise", r"lateral raise|front raise")
mv("face-pull", "Face Pull", r"face pull")
mv("tire-flip", "Tire Flip", r"tire flip|tyre flip")

# --- generic cardio last, so "ring row" / "bent over row" / "bike" variants win first
mv("ski-erg", "Ski Erg", r"\bski(?: erg)?\b|skierg")
mv("echo-bike", "Echo / Assault Bike", r"(?:echo|assault|air|airdyne|fan) bike|\bbike(?: erg)?\b|\becho\b|\bassault\b")
mv("row", "Row", r"row(?:ing)?(?: erg| machine)?|rower", video="rowing")
mv("run", "Run", r"\brun(?:ning)?\b(?! clock)|\bjog\b|\bsprint")

MOVEMENTS = [dict(m, regex=re.compile(r"(?<![a-z0-9])(?:" + m["pattern"] + r")(?![a-z0-9])")) for m in M]
MOVEMENT_BY_ID = {m["id"]: m for m in MOVEMENTS}
assert len(MOVEMENT_BY_ID) == len(MOVEMENTS), "duplicate movement id"
