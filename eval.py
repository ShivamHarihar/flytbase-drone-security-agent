"""Evaluation harness: scores the v1 baseline and the v2 agent against the
hand-labelled ground truth, then runs the experiments quoted in the report.
Run: python3 eval.py   (writes data/eval_results.json)
"""
import json, os, re, itertools
import groundtruth as GT
import agent as v2agent
from detect import parse_frame as parse_v2
from scenario import frames, telemetry

from v1 import detect as d1, memory as m1, rules as r1, scenario as s1

def norm_cls(w):
    w = w.lower()
    return {"worker": "workers", "people": "person"}.get(w, w)

def run_v1():
    """Replay the original (v1) pipeline and collect detections/entities/alerts."""
    mem, eng = m1.Memory(), r1.AlertEngine()
    dets, alerts = [], []
    for frame, telem in zip(s1.frames(), s1.telemetry()):
        ds, act = d1.parse_frame(frame)
        for d in ds:
            ent = mem.observe(d, act)
            dets.append({"frame_id": frame["frame_id"], "class": norm_cls(d["object"].split()[-1]), "entity": ent["id"]})
        alerts += eng.check(frame, ds, act, mem, telem)
    return dets, mem.all(), alerts

def run_v2(**kw):
    out = v2agent.run(**kw)
    dets = []
    for pf in out["detections"]:
        for d in pf["detections"]:
            dets.append({"frame_id": pf["frame_id"], "class": d["class"], "entity": d["entity_id"]})
    return dets, out["entities"], out["alerts"], out

def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}

def score_detection(dets):
    gt = sorted((f, c) for f, objs in GT.OBJECTS.items() for c, _ in objs)
    pr = sorted((d["frame_id"], d["class"]) for d in dets)
    from collections import Counter
    g, p = Counter(gt), Counter(pr)
    tp = sum((g & p).values())
    return prf(tp, sum(p.values()) - tp, sum(g.values()) - tp)

def score_tracking(dets):
    """Pairwise identity score over detections that match a ground-truth object."""
    gt_by = {}
    for f, objs in GT.OBJECTS.items():
        for c, ident in objs:
            gt_by.setdefault((f, c), []).append(ident)
    matched = []
    used = {}
    for d in dets:
        k = (d["frame_id"], d["class"])
        i = used.get(k, 0)
        if k in gt_by and i < len(gt_by[k]):
            matched.append((gt_by[k][i], d["entity"]))
            used[k] = i + 1
    tp = fp = fn = 0
    for (g1, p1), (g2, p2) in itertools.combinations(matched, 2):
        same_g, same_p = g1 == g2, p1 == p2
        tp += same_g and same_p
        fp += (not same_g) and same_p
        fn += same_g and (not same_p)
    res = prf(tp, fp, fn)
    # how many ground-truth identities map to exactly one entity, and no entity holds two identities
    g2p, p2g = {}, {}
    for g, p in matched:
        g2p.setdefault(g, set()).add(p); p2g.setdefault(p, set()).add(g)
    res["identities_split"] = sum(1 for s in g2p.values() if len(s) > 1)
    res["entities_merged"] = sum(1 for s in p2g.values() if len(s) > 1)
    return res

def score_entries(dets, entities):
    ents = {e["id"]: e for e in entities}
    votes = {}
    gt_by = {}
    for f, objs in GT.OBJECTS.items():
        for c, ident in objs:
            gt_by.setdefault((f, c), []).append(ident)
    used = {}
    for d in dets:
        k = (d["frame_id"], d["class"])
        i = used.get(k, 0)
        if k in gt_by and i < len(gt_by[k]):
            ident = gt_by[k][i]; used[k] = i + 1
            votes.setdefault(ident, {}).setdefault(d["entity"], 0)
            votes[ident][d["entity"]] += 1
    ok, rows = 0, {}
    for ident, want in GT.ENTRIES.items():
        if ident not in votes:
            rows[ident] = (want, None); continue
        eid = max(votes[ident], key=votes[ident].get)
        got = ents[eid]["entries"]
        rows[ident] = (want, got)
        ok += got == want
    return {"correct": ok, "total": len(GT.ENTRIES), "detail": {k: {"want": v[0], "got": v[1]} for k, v in rows.items()}}

def score_alerts(alerts):
    got = [(a["rule"][:2], a["frame_id"]) for a in alerts]
    g = list(GT.ALERTS)
    tp = 0
    remaining = list(got)
    for x in g:
        if x in remaining:
            remaining.remove(x); tp += 1
    res = prf(tp, len(remaining), len(g) - tp)
    res["raised"] = len(alerts)
    res["false_alerts"] = [f"{r}@frame{f}" for r, f in remaining]
    res["missed"] = [f"{r}@frame{f}" for r, f in g if (r, f) not in got]
    res["with_recommendation"] = sum(1 for a in alerts if a.get("recommendation"))
    return res

# ---- robustness: paraphrased captions the pipeline was NOT built around -----
ROBUST = [
    ("A man scaling the north fence.", {"person"}, {"fence_climb"}),
    ("An individual jiggling the garage door handle.", {"person"}, {"tampering"}),
    ("A pickup truck entered the main gate.", {"truck"}, set()),
    ("A grey sedan parked in the parking lot.", {"car"}, set()),
    ("Two people lingering near the main gate.", {"person"}, {"loitering"}),
    ("A white delivery van at the loading dock. One worker unloading parcels.", {"van", "workers"}, {"delivery"}),
    ("A woman walking a dog outside the fence.", {"person", "dog"}, set()),
    ("A security guard checking the gate.", {"guard"}, set()),
    ("Garage empty. The person is gone.", set(), set()),
    ("Parking lot emptying. Employees leaving.", {"employees"}, set()),
    ("A red hatchback and a black SUV waiting at the main gate.", {"car", "suv"}, set()),
    ("A lorry arrived at the loading dock.", {"truck"}, set()),
    ("No vehicles. Property quiet.", set(), set()),
    ("An intruder tugging the garage door.", {"person"}, {"tampering"}),
    ("The blue Ford F150 truck is idling at the garage.", {"truck"}, set()),
    # honest failures: things the parser has no words for
    ("A figure crouching beside a motorbike near the gate.", {"person", "motorbike"}, set()),
    ("Someone is cutting the fence with bolt cutters.", {"person"}, {"fence_cut"}),
    ("A group of teenagers hanging around the main gate.", {"person"}, {"loitering"}),
]

def run_robust():
    rows = []
    for cap, want_c, want_a in ROBUST:
        fr = {"description": cap, "zone": "main_gate", "time": "12:00", "frame_id": 0}
        ds1, a1 = d1.parse_frame(fr)
        c1 = {norm_cls(d["object"].split()[-1]) for d in ds1}
        ds2, a2 = parse_v2(fr)
        c2 = {d["class"] for d in ds2}
        # v1 activity names differ for the same idea, map them
        a1n = {"standing": "standing", "loitering": "loitering", "fence_climb": "fence_climb",
               "tampering": "tampering", "delivery": "delivery"} 
        ok1 = c1 == want_c and want_a <= set(a1)
        ok2 = c2 == want_c and want_a <= set(a2)
        rows.append({"caption": cap, "v1_ok": ok1, "v2_ok": ok2, "v1": sorted(c1), "v2": sorted(c2)})
    return rows

# ---- experiments --------------------------------------------------------
def exp_loiter_sweep():
    rows = []
    for count, window in itertools.product([2, 3, 4], [15, 30, 60]):
        _, _, alerts, _ = run_v2(rule_kwargs={"loiter_count": count, "loiter_window": window})
        r2 = [a for a in alerts if a["rule"] == "R2_loitering"]
        hit = any(a["frame_id"] in (2, 3, 4) for a in r2)
        rows.append({"count": count, "window": window, "loiter_found": hit, "false_loiter_alerts": len([a for a in r2 if a["frame_id"] not in (2, 3, 4)])})
    return rows

def exp_continuity_sweep():
    rows = []
    for cont in [5, 10, 15, 30, 60, 120, 200]:
        dets, ents, alerts, _ = run_v2(memory_kwargs={"continuity": cont})
        t = score_tracking(dets)
        rows.append({"continuity_min": cont, "pair_f1": t["f1"], "split": t["identities_split"], "merged": t["entities_merged"],
                     "intrusion_linked": any(a["rule"] == "R8_intrusion_sequence" for a in alerts)})
    dets, ents, alerts, _ = run_v2(memory_kwargs={"cross_zone": False})
    t = score_tracking(dets)
    rows.append({"continuity_min": "15, same zone only", "pair_f1": t["f1"], "split": t["identities_split"], "merged": t["entities_merged"],
                 "intrusion_linked": any(a["rule"] == "R8_intrusion_sequence" for a in alerts)})
    return rows

QA = [
    ("What objects were in the video?", ["truck", "forklift", "dog"]),
    ("Show all truck events", ["08:15", "12:22"]),
    ("Any alerts at midnight?", ["00:12", "loitering"]),
    ("When was the blue truck first seen?", ["08:15"]),
    ("Summarize the video", ["intrusion", "loitering"]),
    ("Was there a break-in attempt?", ["03:47", "garage"]),
    ("How many times did the blue truck enter?", ["2"]),
    ("What happened at the garage between 03:00 and 04:00?", ["03:47"]),
    ("Who was at the main gate at night?", ["00:12", "person"]),
    ("What should I do about the fence incident?", ["security"]),
    ("Where was the blue truck at 12:05?", ["garage"]),
    ("Was the security van ever flagged?", ["never triggered"]),
    ("Any critical alerts in the morning?", ["no alerts match"]),
    ("Show all dog sightings", ["13:00", "22:10"]),
    ("How many vehicles were seen?", ["7"]),
    ("Did the same person who climbed the fence reach the garage?", ["yes", "03:47"]),
]

def run_qa(html_path, data_json=None):
    """Run the page's own answer() JS in node against the page's own data."""
    import subprocess, tempfile
    h = open(html_path).read()
    i = h.index("const DATA = "); j = h.index(";\n", i)
    data_js = h[i:j + 1]
    a = h.index("const ZONE_WORDS") if "const ZONE_WORDS" in h else h.index("function answer(q)")
    b = h.index("function ask()")
    pre = ("\nconst detByFrame={};(DATA.detections||[]).forEach(d=>detByFrame[d.frame_id]=d.detections);"
           "const entById={};DATA.entities.forEach(e=>entById[e.id]=e);")
    code = data_js + pre + "\nconst fmtZone=z=>z.replace(/_/g,' ');\n" + h[a:b] + \
        "\nconst qs=" + json.dumps([q for q, _ in QA]) + ";\nconsole.log(JSON.stringify(qs.map(q=>{try{return answer(q)}catch(e){return 'ERROR '+e.message}})));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(code)
    res = subprocess.run(["node", f.name], capture_output=True, text=True)
    answers = json.loads(res.stdout)
    rows, ok = [], 0
    for (q, keys), ans in zip(QA, answers):
        good = all(k.lower() in ans.lower() for k in keys)
        ok += good
        rows.append({"q": q, "ok": good, "answer": ans[:160]})
    return {"passed": ok, "total": len(QA), "rows": rows}

def main(old_html, new_html):
    dets1, ents1, al1 = run_v1()
    dets2, ents2, al2, out = run_v2()
    res = {
        "v1": {"detection": score_detection(dets1), "tracking": score_tracking(dets1),
               "entries": score_entries(dets1, ents1), "alerts": score_alerts(al1)},
        "v2": {"detection": score_detection(dets2), "tracking": score_tracking(dets2),
               "entries": score_entries(dets2, ents2), "alerts": score_alerts(al2)},
        "robustness": run_robust(),
        "loiter_sweep": exp_loiter_sweep(),
        "continuity_sweep": exp_continuity_sweep(),
    }
    if old_html and os.path.exists(old_html):
        res["qa_v1"] = run_qa(old_html)
    if new_html and os.path.exists(new_html):
        res["qa_v2"] = run_qa(new_html)
    os.makedirs("data", exist_ok=True)
    json.dump(res, open("data/eval_results.json", "w"), indent=1)
    return res

if __name__ == "__main__":
    import sys
    r = main(sys.argv[1] if len(sys.argv) > 1 else None, sys.argv[2] if len(sys.argv) > 2 else None)
    for v in ("v1", "v2"):
        print(v, "det", r[v]["detection"], "\n  trk", r[v]["tracking"], "\n  ent", r[v]["entries"]["correct"], "/", r[v]["entries"]["total"], r[v]["entries"]["detail"], "\n  alerts", r[v]["alerts"])
    print("robust v1", sum(x["v1_ok"] for x in r["robustness"]), "v2", sum(x["v2_ok"] for x in r["robustness"]), "of", len(r["robustness"]))
    for x in r["robustness"]: print("  ", x["v1_ok"], x["v2_ok"], x["caption"], x["v1"], x["v2"])
    for x in r["loiter_sweep"]: print(x)
    for x in r["continuity_sweep"]: print(x)
    for k in ("qa_v1", "qa_v2"):
        if k in r: print(k, r[k]["passed"], "/", r[k]["total"])
