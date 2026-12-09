"""Entity memory: re-identifies objects across frames so the agent can say
'the blue Ford F150 entered twice today' instead of logging raw sightings.

Identity key = (color, make_model, base object word). A person with no
attributes is tracked per-zone with a 30-minute continuity window.
"""
import datetime as dt


def _minutes(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


class Memory:
    def __init__(self):
        self.entities = {}  # key -> entity record

    def _key(self, det):
        if det["kind"] == "person" and not det["color"]:
            # attribute-less people: track per-zone continuity
            return ("person@", det["zone"])
        return ("vehicle" if det["kind"] == "vehicle" else det["kind"],
                det["color"], det["make_model"] or det["object"])

    def observe(self, det, activity):
        key = self._key(det)
        ent = self.entities.get(key)
        if ent is None:
            ent = {
                "id": f"E{len(self.entities)+1}",
                "label": det["object"],
                "kind": det["kind"],
                "color": det["color"],
                "make_model": det["make_model"],
                "sightings": [],
                "entries": 0,
                "exits": 0,
                "zones": [],
                "first_seen": det["time"],
                "last_seen": det["time"],
            }
            self.entities[key] = ent
        gap = _minutes(det["time"]) - _minutes(ent["last_seen"])
        # a long gap between sightings = a new visit (re-entry), not continuity
        if activity and "entry" in activity:
            ent["entries"] += 1
        if activity and "exit" in activity:
            ent["exits"] += 1
        if gap > 30 and ent["sightings"] and det["kind"] == "vehicle":
            ent["entries"] += 1  # returned without an explicit 'entered' caption
        ent["sightings"].append({"time": det["time"], "zone": det["zone"],
                                 "frame_id": det["frame_id"]})
        ent["last_seen"] = det["time"]
        if det["zone"] not in ent["zones"]:
            ent["zones"].append(det["zone"])
        return ent

    def all(self):
        return list(self.entities.values())
