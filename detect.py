"""Detection parser: turns frame caption text into structured detections.

In production this layer would be a VLM (e.g. a YOLO/CLIP stack captioning
each frame). Here the simulator feeds text captions, and this parser does
the same structuring a VLM pipeline's post-processor would do: objects,
attributes (color, make/model), counts, activity, zone.
"""
import re

COLORS = ["blue", "white", "silver", "red", "black", "yellow", "grey", "green"]
MAKES = ["Ford F150", "Honda Civic", "Toyota Corolla"]
OBJECT_WORDS = {
    "truck": "vehicle", "van": "vehicle", "suv": "vehicle", "car": "vehicle",
    "forklift": "vehicle", "cyclist": "person", "person": "person",
    "people": "person", "employees": "person", "workers": "person",
    "worker": "person", "guard": "person", "dog": "animal",
}

OBJECT_RE = re.compile(
    r"(?:an?\s+|the\s+|three\s+|two\s+|one\s+)?((?:" + "|".join(COLORS) + r")\s+)?"
    r"((?:" + "|".join(m.replace(" ", r"\s+") for m in MAKES) + r")\s+)?"
    r"(truck|van|suv|car|forklift|cyclist|person|people|employees|workers|worker|guard|dog)",
    re.I,
)

EMPTY_PATTERNS = ["no objects visible", "property quiet", "empty", "charging. no patrol"]


def parse_frame(frame):
    """Return list of detections for one frame."""
    desc = frame["description"]
    low = desc.lower()
    detections = []
    if not any(p in low for p in EMPTY_PATTERNS):
        for m in OBJECT_RE.finditer(desc):
            color, make, obj = m.group(1), m.group(2), m.group(3)
            kind = OBJECT_WORDS[obj.lower()]
            # guards/employees/workers are known-staff; plain 'person' is unknown
            staff = obj.lower() in ("employees", "workers", "worker", "guard")
            name = " ".join(x.strip() for x in [color, make, obj] if x)
            detections.append({
                "object": name.lower(),
                "kind": kind,
                "color": color.lower() if color else None,
                "make_model": " ".join(make.split()) if make else None,
                "staff": staff,
                "zone": frame["zone"],
                "time": frame["time"],
                "frame_id": frame["frame_id"],
            })
    # activity flags from the caption
    activity = []
    for kw, tag in [("climbing", "fence_climb"), ("loitering", "loitering"),
                    ("pacing", "loitering"), ("standing", "standing"),
                    ("pulling the handle", "tampering"), ("unloading", "delivery"),
                    ("entered", "entry"), ("exited", "exit"), ("left", "exit")]:
        if kw in low:
            activity.append(tag)
    return detections, activity
