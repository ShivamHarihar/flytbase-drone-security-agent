"""Detection parser v2: turns a frame caption into structured detections.

The simulator feeds text captions (what a VLM would output). This parser does
the structuring a VLM post-processor would do. v2 changes vs v1 (see eval.py):
  * sentence-level parsing, so "Parking lot empty. The person is gone." is
    handled per sentence instead of dropping or keeping a whole frame
  * word-boundary matching (v1 matched "car" inside "cars" and skipped a frame
    because "emptying" contains "empty")
  * make/model words imply a type ("Honda Civic" -> car), v1 missed those
  * descriptors (security / delivery / stray) and a role for each detection,
    so a security van is not the same thing as a delivery van
  * synonyms (man, individual, pickup, lorry, sedan ...) for unseen captions
"""
import re

COLORS = ["blue", "white", "silver", "red", "black", "yellow", "grey", "gray", "green"]
MAKES = {"ford f150": "truck", "honda civic": "car", "toyota corolla": "car"}
DESCRIPTORS = ["security", "delivery", "stray"]

# noun -> (canonical class, kind)
NOUNS = {
    "truck": ("truck", "vehicle"), "pickup": ("truck", "vehicle"), "lorry": ("truck", "vehicle"),
    "van": ("van", "vehicle"), "suv": ("suv", "vehicle"),
    "car": ("car", "vehicle"), "sedan": ("car", "vehicle"), "hatchback": ("car", "vehicle"),
    "forklift": ("forklift", "vehicle"),
    "cyclist": ("cyclist", "person"),
    "person": ("person", "person"), "man": ("person", "person"), "woman": ("person", "person"),
    "individual": ("person", "person"), "intruder": ("person", "person"),
    "trespasser": ("person", "person"), "figure": ("person", "person"),
    "people": ("person", "person"),
    "guard": ("guard", "person"),
    "employees": ("employees", "person"), "employee": ("employees", "person"),
    "workers": ("workers", "person"), "worker": ("workers", "person"),
    "dog": ("dog", "animal"),
}
STAFF_CLASSES = {"guard", "employees", "workers"}
COUNTS = {"one": 1, "two": 2, "three": 3, "four": 4, "a": 1, "an": 1}

NOUN_RE = "|".join(sorted(NOUNS, key=len, reverse=True))
MAKE_RE = "|".join(m.replace(" ", r"\s+") for m in MAKES)
OBJ_RE = re.compile(
    r"\b(?:(?P<det>an?|the|one|two|three|four)\s+)?"
    r"(?:(?P<same>same)\s+)?"
    r"(?:(?P<desc>" + "|".join(DESCRIPTORS) + r")\s+)?"
    r"(?:(?P<color>" + "|".join(COLORS) + r")\s+)?"
    r"(?:(?P<desc2>" + "|".join(DESCRIPTORS) + r")\s+)?"
    r"(?:(?P<make>" + MAKE_RE + r")\s*)?"
    r"(?:(?P<noun>" + NOUN_RE + r")\b)?", re.I)

# a sentence that says nothing is there, or says the object is gone
ABSENT = re.compile(r"\b(empty|no objects visible|is gone|are gone|no patrol|quiet|closed|clear)\b", re.I)
# a sentence can say "emptying": that is NOT absent (word boundary above)

ACTIVITY = [
    (r"\b(climbing|scaling|scaled|climbed)\b", "fence_climb"),
    (r"\b(pulling|tugging|jiggling|prying|forcing)\b.*\b(handle|door|lock)\b", "tampering"),
    (r"\b(pacing|loitering|lingering|hanging around)\b", "loitering"),
    (r"\bstanding\b", "standing"),
    (r"\binside the property\b", "inside_perimeter"),
    (r"\b(entered|arrived|arriving)\b", "entry"),
    (r"\b(exited)\b", "exit_confirmed"),
    (r"\b(left|leaving|departed|leave)\b", "exit_tentative"),
    (r"\bunloading\b", "delivery"),
]

def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]

def parse_frame(frame):
    """Return (detections, activity) for one frame."""
    desc = frame["description"]
    detections, activity = [], []
    for sent in _sentences(desc):
        low = sent.lower()
        if ABSENT.search(low) and not re.search(r"\bbut\b", low):
            # sentences such as "Garage area empty." or "The person is gone."
            continue
        for tag_re, tag in ACTIVITY:
            if re.search(tag_re, low) and tag not in activity:
                activity.append(tag)
        for m in OBJ_RE.finditer(sent):
            noun = m.group("noun")
            make = m.group("make")
            if not noun and not make:
                continue
            if noun is None and make:
                cls, kind = MAKES[re.sub(r"\s+", " ", make.lower())], "vehicle"
            else:
                cls, kind = NOUNS[noun.lower()]
            if make:
                cls = MAKES[re.sub(r"\s+", " ", make.lower())]
            color = m.group("color").lower() if m.group("color") else None
            descr = (m.group("desc") or m.group("desc2") or "")
            descr = descr.lower() or None
            det = (m.group("det") or "").lower()
            same = bool(m.group("same")) or det == "the"
            count = COUNTS.get(det, 1)
            if noun and noun.lower() in ("people", "employees", "workers"):
                count = max(count, 2)
            outside = bool(re.search(r"outside the fence", low))
            role = "unknown" if kind == "person" else kind
            if cls in STAFF_CLASSES:
                role = "staff"
            elif cls == "cyclist":
                role = "courier"
            elif cls == "person" and outside:
                role = "passerby"
            elif descr == "security":
                role = "staff"
            elif descr == "delivery":
                role = "courier" if kind == "vehicle" else role
            make_model = " ".join(w.capitalize() if w != "f150" else "F150"
                                  for w in re.sub(r"\s+", " ", make.lower()).split()) if make else None
            base = noun.lower() if noun else cls
            if role == "unknown" and cls == "person":
                base = "unknown person"
            elif role == "passerby":
                base = "passer-by"
            name = " ".join(x for x in [color, descr, make_model, base] if x)
            detections.append({
                "object": name.lower(), "class": cls, "kind": kind, "role": role,
                "color": color, "make_model": make_model, "descriptor": descr,
                "staff": role == "staff", "count": count, "continues": same,
                "outside_fence": outside,
                "zone": frame["zone"], "time": frame["time"], "frame_id": frame["frame_id"],
            })
    return detections, activity
