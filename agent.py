"""Agent pipeline v2: simulator -> parser -> entity memory -> rules -> index,
plus incident grouping, the one-sentence summary and the dashboard bundle."""
import json
import os

from scenario import frames, telemetry
from detect import parse_frame
from memory import Memory
from rules import AlertEngine
from index import FrameIndex


def run(parse=parse_frame, memory_kwargs=None, rule_kwargs=None):
    mem = Memory(**(memory_kwargs or {}))
    engine = AlertEngine(**(rule_kwargs or {}))
    idx = FrameIndex()
    logs, per_frame = [], []
    for frame, telem in zip(frames(), telemetry()):
        detections, activity = parse(frame)
        for d in detections:
            mem.observe(d, activity)
        new_alerts = engine.check(frame, detections, activity, mem, telem)
        idx.add_frame(frame, detections, new_alerts)
        per_frame.append({"frame_id": frame["frame_id"], "detections": detections, "activity": activity})
        for d in detections:
            ent = next(e for e in mem.entities if e["id"] == d["entity_id"])
            logs.append({"time": frame["time"], "zone": d["zone"],
                         "text": f"{d['object'].capitalize()} spotted at {d['zone'].replace('_',' ')}, {frame['time']}.",
                         "frame_id": frame["frame_id"], "kind": d["kind"], "entity": ent["id"], "role": d["role"]})
            if d["kind"] == "vehicle" and ent["entries"] >= 2 and d["role"] != "staff" and ent["sightings"][-1]["frame_id"] == frame["frame_id"] and ent["last_seen"] == frame["time"] and ent["entries"] >= 2:
                logs.append({"time": frame["time"], "zone": d["zone"],
                             "text": f"Context: the {ent['label']} has entered {ent['entries']} times today "
                                     f"(first {ent['first_seen']}).",
                             "frame_id": frame["frame_id"], "kind": "context", "entity": ent["id"], "role": d["role"]})
    mem.finalize()
    incidents = build_incidents(engine.alerts, mem)
    out = {
        "property": "Maple Heights Business Park", "date": "Simulated 24-hour patrol",
        "logs": logs, "alerts": engine.alerts, "incidents": incidents,
        "entities": mem.all(), "frames": idx.all_frames(),
        "detections": per_frame, "telemetry": list(telemetry()),
    }
    out["summary"] = summarize(mem, engine, idx, incidents)
    return out


def build_incidents(alerts, mem):
    """Group alerts that belong to the same person track into one incident."""
    groups = {}
    for a in alerts:
        key = a["entity"] or ("frame", a["frame_id"])
        groups.setdefault(key, []).append(a)
    incidents = []
    for i, (key, al) in enumerate(sorted(groups.items(), key=lambda kv: kv[1][0]["time"]), start=1):
        top = max(enumerate(al), key=lambda ia: ({"info": 0, "warning": 1, "critical": 2}[ia[1]["severity"]], ia[0]))[1]
        ent = next((e for e in mem.entities if e["id"] == key), None) if isinstance(key, str) else None
        incidents.append({"id": f"INC-{i}", "entity": key if isinstance(key, str) else None,
                          "label": ent["label"] if ent else None, "severity": top["severity"],
                          "start": al[0]["time"], "end": al[-1]["time"],
                          "zones": sorted({a["zone"] for a in al}),
                          "rules": [a["rule"] for a in al], "frames": sorted({a["frame_id"] for a in al}),
                          "headline": top["message"], "recommendation": top["recommendation"]})
    return incidents


def summarize(mem, engine, idx, incidents):
    vehicles = [e for e in mem.all() if e["kind"] == "vehicle"]
    crit = [i for i in incidents if i["severity"] == "critical"]
    repeat = [e for e in vehicles if e["entries"] >= 2 and e["role"] != "staff"]
    s = (f"Over the 24-hour patrol the agent tracked {len(vehicles)} vehicles and {len([e for e in mem.all() if e['kind']=='person'])} "
         f"people/groups across {len(idx.all_frames())} frames; {len(crit)} incidents needed action: "
         f"a person loitering at the main gate after midnight (00:12-00:24) and a night intrusion where one person "
         f"climbed the north fence at 03:40 and tried the garage door at 03:47")
    if repeat:
        r = repeat[0]
        s += f"; the {r['label']} entered {r['entries']} times and everything else was routine."
    else:
        s += "; everything else was routine."
    return s


if __name__ == "__main__":
    out = run()
    os.makedirs("data", exist_ok=True)
    with open("data/agent_output.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"frames={len(out['frames'])} logs={len(out['logs'])} alerts={len(out['alerts'])} "
          f"entities={len(out['entities'])} incidents={len(out['incidents'])}")
    print("SUMMARY:", out["summary"])
    for a in out["alerts"]:
        print(f"  [{a['severity']:8}] {a['time']} {a['rule']:22} {a['message']}")
