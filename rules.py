"""Rule engine: raises security/safety alerts over detections + memory.

Each rule is a small function the agent evaluates per frame. This set was
drafted with an AI assistant and then hand-tuned against the test suite.
"""
SEVERITY = {"info": 0, "warning": 1, "critical": 2}


def _minutes(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def is_night(t):
    m = _minutes(t)
    return m >= 22 * 60 or m < 5 * 60


class AlertEngine:
    def __init__(self):
        self.alerts = []
        self._loiter_track = {}  # (zone, kind) -> [times]
        self._fired = set()      # dedup keys
        self._battery_low = False  # edge-trigger for R7

    def _fire(self, key, severity, message, frame, rule):
        if key in self._fired:
            return None
        self._fired.add(key)
        a = {"severity": severity, "message": message, "time": frame["time"],
             "zone": frame["zone"], "frame_id": frame["frame_id"], "rule": rule}
        self.alerts.append(a)
        return a

    def check(self, frame, detections, activity, memory, telem):
        new = []
        t = frame["time"]

        # R1: unknown person on property at night
        for d in detections:
            if d["kind"] == "person" and not d["staff"] and is_night(t):
                a = self._fire(("night_person", d["zone"]),
                               "warning",
                               f"Unknown person at {d['zone'].replace('_',' ')} at {t} (night hours).",
                               frame, "R1_night_person")
                if a: new.append(a)

        # R2: loitering - same unknown person seen in 3+ frames within 30 min
        for d in detections:
            if d["kind"] == "person" and not d["staff"]:
                k = (d["zone"], "person")
                times = [x for x in self._loiter_track.get(k, [])
                         if _minutes(t) - _minutes(x) <= 30]
                times.append(t)
                self._loiter_track[k] = times
                if len(times) >= 3:
                    a = self._fire(("loiter", d["zone"]),
                                   "warning" if not is_night(t) else "critical",
                                   f"Person loitering at {d['zone'].replace('_',' ')}, {t} - seen {len(times)}x in 30 min.",
                                   frame, "R2_loitering")
                    if a: new.append(a)

        # R3: fence climbing / perimeter breach
        if "fence_climb" in activity:
            a = self._fire(("fence", frame["zone"]), "critical",
                           f"Perimeter breach: person climbing {frame['zone'].replace('_',' ')} at {t}.",
                           frame, "R3_perimeter_breach")
            if a: new.append(a)

        # R4: tampering with a door
        if "tampering" in activity:
            a = self._fire(("tamper", frame["zone"]), "critical",
                           f"Possible break-in attempt: person pulling {frame['zone'].replace('_',' ')} door handle at {t}.",
                           frame, "R4_tampering")
            if a: new.append(a)

        # R5: repeated entry by the same vehicle (>=2 entries in a day)
        for d in detections:
            if d["kind"] == "vehicle":
                ent = memory._key(d)
                rec = memory.entities.get(ent)
                if rec and rec["entries"] >= 2:
                    a = self._fire(("repeat", ent), "info",
                                   f"Repeat visitor: {rec['label']} entered {rec['entries']}x today "
                                   f"(first {rec['first_seen']}, latest {t}).",
                                   frame, "R5_repeat_entry")
                    if a: new.append(a)

        # R6: unknown vehicle at night
        for d in detections:
            if d["kind"] == "vehicle" and is_night(t) and "security van" not in d["object"]:
                a = self._fire(("night_vehicle", d["object"], d["zone"]), "warning",
                               f"Vehicle ({d['object']}) active at {d['zone'].replace('_',' ')} at {t} (night hours).",
                               frame, "R6_night_vehicle")
                if a: new.append(a)

        # R7: telemetry safety - low battery away from dock (edge-triggered)
        low = telem["battery_pct"] < 20 and telem["zone"] != "dock"
        if low and not self._battery_low:
            a = self._fire(("battery",), "warning",
                           f"Drone battery low ({telem['battery_pct']}%) away from dock at {t}.",
                           frame, "R7_low_battery")
            if a: new.append(a)
        self._battery_low = low

        return new
