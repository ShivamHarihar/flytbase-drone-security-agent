"""Entity memory v2: identity across frames, across zones and across the day.

Three identity strategies, picked by what the detection tells us:
  1. Known staff / groups (guard, employees, workers, courier): identity = role.
  2. Vehicles: identity = (class, color, make/model, descriptor). A detection
     with fewer attributes ("the van") links to the most recent compatible
     entity, so "the white security van" and "the van" are the same object.
  3. Unknown people: no attributes to match, so identity = time continuity.
     A sighting within CONTINUITY_MIN minutes of the last unknown-person
     sighting (in ANY zone) continues that track. This is what links the
     03:40 fence climber to the 03:47 garage tamperer. Longer gaps = new person.

Vehicle visits: an entry is counted on first sight, after a confirmed exit
("exited through the gate") or after the vehicle was out of sight longer than
RETURN_GAP_MIN. "Leaving the loading dock" is only a *tentative* exit: if the
vehicle shows up again within EXIT_CONFIRM_MIN it was just moving on site.
"""
CONTINUITY_MIN = 15
EXIT_CONFIRM_MIN = 10
RETURN_GAP_MIN = 120


def minutes(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


class Memory:
    def __init__(self, continuity=CONTINUITY_MIN, cross_zone=True):
        self.continuity = continuity
        self.cross_zone = cross_zone
        self.entities = []          # ordered list of entity dicts
        self._unknown_tracks = []   # entities of role=unknown person
        self._by_key = {}

    # ---- helpers -------------------------------------------------------
    def _new(self, det, key):
        ent = {"id": f"E{len(self.entities)+1}", "label": det["object"], "class": det["class"],
               "kind": det["kind"], "role": det["role"], "color": det["color"],
               "make_model": det["make_model"], "descriptor": det["descriptor"],
               "sightings": [], "entries": 0, "exits": 0, "zones": [],
               "first_seen": det["time"], "last_seen": det["time"],
               "on_site": False, "pending_exit": None, "frames": []}
        if det["role"] == "unknown" and det["kind"] == "person":
            n = sum(1 for e in self.entities if e["role"] == "unknown" and e["kind"] == "person") + 1
            ent["label"] = f"unknown person #{n} (first seen {det['time']}, {det['zone'].replace('_', ' ')})"
        self.entities.append(ent)
        self._by_key[key] = ent
        return ent

    def _match_vehicle(self, det):
        cands = [e for e in self.entities if e["kind"] == "vehicle" and e["class"] == det["class"]
                 and (det["color"] is None or e["color"] in (None, det["color"]))
                 and (det["make_model"] is None or e["make_model"] in (None, det["make_model"]))
                 and (det["descriptor"] is None or e["descriptor"] in (None, det["descriptor"]))]
        # exact attribute match wins, else most recently seen compatible entity
        exact = [e for e in cands if e["color"] == det["color"] and e["make_model"] == det["make_model"]
                 and e["descriptor"] == det["descriptor"]]
        pool = exact or cands
        if pool:
            return max(pool, key=lambda e: minutes(e["last_seen"]))
        return None

    def _match_unknown(self, det):
        last = None
        for e in self._unknown_tracks:
            if last is None or minutes(e["last_seen"]) > minutes(last["last_seen"]):
                last = e
        if last is None:
            return None
        gap = minutes(det["time"]) - minutes(last["last_seen"])
        if gap <= self.continuity and (self.cross_zone or det["zone"] in last["zones"]):
            return last
        if det["continues"] and gap <= 60 and (self.cross_zone or det["zone"] in last["zones"]):
            return last
        return None

    # ---- main entry ----------------------------------------------------
    def observe(self, det, activity):
        ent = None
        if det["kind"] == "vehicle":
            ent = self._match_vehicle(det)
            if ent is None:
                ent = self._new(det, ("veh", len(self.entities)))
        elif det["role"] == "unknown":
            ent = self._match_unknown(det)
            if ent is None:
                ent = self._new(det, ("unk", len(self.entities)))
                self._unknown_tracks.append(ent)
        else:
            key = (det["role"], det["class"], det["descriptor"])
            if det["kind"] == "animal":
                key = ("animal", det["class"], det["descriptor"], det["outside_fence"] or det["zone"] == "parking_lot" and det["descriptor"] is None)
            ent = self._by_key.get(key) or self._new(det, key)

        t = minutes(det["time"])
        if det["kind"] == "vehicle":
            self._visit(ent, det, activity, t)
        ent["sightings"].append({"time": det["time"], "zone": det["zone"], "frame_id": det["frame_id"]})
        ent["frames"].append(det["frame_id"])
        ent["last_seen"] = det["time"]
        if det["zone"] not in ent["zones"]:
            ent["zones"].append(det["zone"])
        det["entity_id"] = ent["id"]
        return ent

    def _visit(self, ent, det, activity, t):
        if not ent["on_site"]:
            ent["entries"] += 1
            ent["on_site"] = True
        else:
            prev = minutes(ent["last_seen"])
            pend = ent["pending_exit"]
            if pend is not None and t - pend[0] > EXIT_CONFIRM_MIN:
                ent["exits"] += 1               # tentative exit was real
                ent["entries"] += 1             # and this is a return visit
            elif pend is None and t - prev > RETURN_GAP_MIN:
                ent["exits"] += 1               # implicit exit while out of view
                ent["entries"] += 1
            # a sighting soon after "leaving" means it only moved on site
        ent["pending_exit"] = None
        if "exit_confirmed" in activity:
            ent["exits"] += 1
            ent["on_site"] = False
        elif "exit_tentative" in activity:
            ent["pending_exit"] = (t,)

    def finalize(self):
        for e in self.entities:
            if e["kind"] == "vehicle" and e["pending_exit"] is not None:
                e["exits"] += 1
                e["on_site"] = False
                e["pending_exit"] = None
        return self.entities

    def all(self):
        return self.entities
