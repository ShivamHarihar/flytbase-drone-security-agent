"""Rule engine v2. Deterministic, explainable: every alert names its rule and
carries a recommendation. v2 changes vs v1 (measured in eval.py):
  * rules key on the person TRACK, not the zone, so one intruder is one alert
    chain instead of three unrelated "unknown person" warnings
  * R2 loitering = same track, same zone, N sightings in a window (a person
    moving across the site is not loitering)
  * R5 repeat-visit ignores known staff vehicles (v1 flagged the security van)
  * R8 NEW: intrusion sequence (breach followed by tampering by the same track)
    escalates to one critical incident with an action for the owner
"""
import copy

SEVERITY = {"info": 0, "warning": 1, "critical": 2}
DEFAULTS = {"night_start": 22, "night_end": 5, "loiter_count": 3, "loiter_window": 30,
            "battery_low": 20, "seq_window": 30}

RECO = {
    "R1_night_person": "Check the live gate/yard camera or call the guard on duty. No dispatch yet; escalate if the person stays or moves inside.",
    "R2_loitering": "Send the guard to the spot and use the drone speaker/spotlight. Log the visit.",
    "R3_perimeter_breach": "Dispatch security now and notify the owner. Keep the drone tracking the person.",
    "R4_tampering": "Treat as a break-in attempt: call security and the police, record video evidence from the drone.",
    "R5_repeat_entry": "No action needed. Confirm the visit was expected (delivery schedule).",
    "R6_night_vehicle": "Verify the vehicle against the night-access list.",
    "R7_low_battery": "Return the drone to the dock and swap in a second unit if one is available.",
    "R8_intrusion_sequence": "Single incident: the same person climbed the fence, then tried the garage. Call police, send security to the garage, lock down the north side.",
}


def _m(t):
    h, mi = t.split(":")
    return int(h) * 60 + int(mi)


class AlertEngine:
    def __init__(self, **cfg):
        self.cfg = {**DEFAULTS, **cfg}
        self.alerts = []
        self._fired = set()
        self._battery_low = False
        self._track_zone_times = {}   # (entity_id, zone) -> [minutes]
        self._track_events = {}       # entity_id -> {"breach": alert, "tamper": alert}

    def is_night(self, t):
        h = _m(t) / 60
        return h >= self.cfg["night_start"] or h < self.cfg["night_end"]

    def _fire(self, key, severity, message, frame, rule, entity=None, extra=None):
        if key in self._fired:
            return None
        self._fired.add(key)
        a = {"severity": severity, "message": message, "time": frame["time"],
             "zone": frame["zone"], "frame_id": frame["frame_id"], "rule": rule,
             "entity": entity, "recommendation": RECO[rule]}
        if extra:
            a.update(extra)
        self.alerts.append(a)
        return a

    def check(self, frame, detections, activity, memory, telem):
        new, t, z = [], frame["time"], frame["zone"].replace("_", " ")
        night = self.is_night(t)
        for d in detections:
            if d["kind"] == "person" and d["role"] == "unknown":
                eid = d["entity_id"]
                # R1: unknown person at night (once per person track)
                if night:
                    a = self._fire(("R1", eid), "warning",
                                   f"Unknown person at {z} at {t} (night hours).", frame, "R1_night_person", eid)
                    if a: new.append(a)
                # R2: loitering = N sightings, same track, same zone, inside window
                times = self._track_zone_times.setdefault((eid, d["zone"]), [])
                times[:] = [x for x in times if _m(t) - x <= self.cfg["loiter_window"]] + [_m(t)]
                if len(times) >= self.cfg["loiter_count"]:
                    a = self._fire(("R2", eid, d["zone"]), "critical" if night else "warning",
                                   f"Person loitering at {z}, {t} - seen {len(times)}x in {self.cfg['loiter_window']} min.",
                                   frame, "R2_loitering", eid)
                    if a: new.append(a)
        # R3 / R4 act on the unknown person in the frame
        actor = next((d for d in detections if d["kind"] == "person" and d["role"] == "unknown"), None)
        if "fence_climb" in activity:
            a = self._fire(("R3", frame["zone"]), "critical",
                           f"Perimeter breach: person climbing {z} at {t}.", frame, "R3_perimeter_breach",
                           actor["entity_id"] if actor else None)
            if a:
                new.append(a)
                if actor: self._track_events.setdefault(actor["entity_id"], {})["breach"] = a
        if "tampering" in activity:
            a = self._fire(("R4", frame["zone"]), "critical",
                           f"Possible break-in attempt: person pulling {z} door handle at {t}.", frame,
                           "R4_tampering", actor["entity_id"] if actor else None)
            if a:
                new.append(a)
                if actor:
                    ev = self._track_events.setdefault(actor["entity_id"], {})
                    ev["tamper"] = a
                    b = ev.get("breach")
                    # R8: same person breached the fence, then tampered
                    if b and _m(t) - _m(b["time"]) <= self.cfg["seq_window"]:
                        a8 = self._fire(("R8", actor["entity_id"]), "critical",
                                        f"Intrusion in progress: the same person crossed the {b['zone'].replace('_',' ')} at "
                                        f"{b['time']} and is now tampering with the {z} door at {t} "
                                        f"({_m(t)-_m(b['time'])} min later).", frame, "R8_intrusion_sequence",
                                        actor["entity_id"], {"related_frames": [b["frame_id"], frame["frame_id"]]})
                        if a8: new.append(a8)
        # R5: repeat visit by a non-staff vehicle
        for d in detections:
            if d["kind"] == "vehicle" and d["role"] != "staff":
                ent = next(e for e in memory.entities if e["id"] == d["entity_id"])
                if ent["entries"] >= 2:
                    a = self._fire(("R5", ent["id"]), "info",
                                   f"Repeat visitor: {ent['label']} entered {ent['entries']}x today "
                                   f"(first {ent['first_seen']}, latest {t}).", frame, "R5_repeat_entry", ent["id"])
                    if a: new.append(a)
        # R6: non-staff vehicle at night
        for d in detections:
            if d["kind"] == "vehicle" and d["role"] != "staff" and night:
                a = self._fire(("R6", d["entity_id"]), "warning",
                               f"Vehicle ({d['object']}) active at {z} at {t} (night hours).", frame,
                               "R6_night_vehicle", d["entity_id"])
                if a: new.append(a)
        # R7: telemetry (edge-triggered)
        low = telem["battery_pct"] < self.cfg["battery_low"] and telem["zone"] != "dock"
        if low and not self._battery_low:
            a = self._fire(("R7", frame["frame_id"]), "warning",
                           f"Drone battery low ({telem['battery_pct']}%) away from dock at {t}.", frame, "R7_low_battery")
            if a: new.append(a)
        self._battery_low = low
        return new
