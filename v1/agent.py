"""Agent pipeline: wires simulator -> parser -> memory -> rules -> index,
and produces the agent's outputs: event logs, alerts, summary, and the
data bundle the dashboard renders.
"""
import json
import os

from .scenario import frames, telemetry
from .detect import parse_frame
from .memory import Memory
from .rules import AlertEngine
from .index import FrameIndex


def run():
    mem = Memory()
    engine = AlertEngine()
    idx = FrameIndex()
    logs = []

    for frame, telem in zip(frames(), telemetry()):
        detections, activity = parse_frame(frame)
        entities = [mem.observe(d, activity) for d in detections]
        new_alerts = engine.check(frame, detections, activity, mem, telem)
        idx.add_frame(frame, detections, new_alerts)

        for d in detections:
            logs.append({
                "time": frame["time"], "zone": d["zone"],
                "text": f"{d['object'].capitalize()} spotted at "
                        f"{d['zone'].replace('_',' ')}, {frame['time']}.",
                "frame_id": frame["frame_id"], "kind": d["kind"],
            })
        # entity-context log lines (the 'twice today' reasoning)
        for d, ent in zip(detections, entities):
            if ent["entries"] >= 2 and d["time"] == ent["last_seen"]:
                logs.append({
                    "time": frame["time"], "zone": d["zone"],
                    "text": f"Context: the {ent['label']} has entered "
                            f"{ent['entries']} times today.",
                    "frame_id": frame["frame_id"], "kind": "context",
                })

    summary = summarize(mem, engine, idx)
    return {
        "property": "Maple Heights Business Park",
        "date": "Simulated 24-hour patrol",
        "logs": logs,
        "alerts": engine.alerts,
        "entities": mem.all(),
        "frames": idx.all_frames(),
        "telemetry": list(telemetry()),
        "summary": summary,
    }


def summarize(mem, engine, idx):
    vehicles = [e for e in mem.all() if e["kind"] == "vehicle"]
    crit = [a for a in engine.alerts if a["severity"] == "critical"]
    warn = [a for a in engine.alerts if a["severity"] == "warning"]
    repeats = [e for e in vehicles if e["entries"] >= 2]
    repeats.sort(key=lambda e: (e["make_model"] is None, -e["entries"]))
    parts = (f"Over the 24-hour patrol the agent tracked {len(vehicles)} vehicles "
             f"and logged {len(idx.all_frames())} frames")
    if repeats:
        r = repeats[0]
        parts += (f", including a {r['label']} that entered {r['entries']} times")
    parts += (f", raising {len(crit)} critical and {len(warn)} warning alerts"
              f" - most notably a night-time perimeter breach and garage tampering "
              f"between 03:40 and 03:53.")
    return parts


if __name__ == "__main__":
    out = run()
    os.makedirs("data", exist_ok=True)
    with open("data/agent_output.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"frames={len(out['frames'])} logs={len(out['logs'])} "
          f"alerts={len(out['alerts'])} entities={len(out['entities'])}")
    print("SUMMARY:", out["summary"])
    for a in out["alerts"]:
        print(f"  [{a['severity']:8}] {a['time']} {a['message']}")
