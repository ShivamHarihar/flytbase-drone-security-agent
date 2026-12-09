"""Behaviour tests for DroneWatch v2 (run: python3 -m pytest -q  or  python3 test_agent.py)."""
from agent import run
from detect import parse_frame
from index import FrameIndex
from rules import AlertEngine
from memory import Memory

OUT = run()
ENT = {e["id"]: e for e in OUT["entities"]}


def alerts(rule):
    return [a for a in OUT["alerts"] if a["rule"] == rule]


def frame(desc, zone="main_gate", t="12:00", i=1):
    return {"description": desc, "zone": zone, "time": t, "frame_id": i}


def test_truck_logged_correctly():
    assert any(l["text"] == "Blue ford f150 truck spotted at garage, 12:00." for l in OUT["logs"])


def test_alert_at_midnight():
    hits = [a for a in OUT["alerts"] if a["zone"] == "main_gate" and a["time"].startswith("00:")]
    assert hits and any(a["severity"] == "critical" and a["rule"] == "R2_loitering" for a in hits)


def test_repeat_entry_recognised():
    f150 = [e for e in OUT["entities"] if e["make_model"] == "Ford F150"]
    assert len(f150) == 1 and f150[0]["entries"] == 2 and f150[0]["exits"] == 2


def test_security_van_and_delivery_van_are_different_entities():
    sec = [e for e in OUT["entities"] if e["descriptor"] == "security"]
    dlv = [e for e in OUT["entities"] if e["descriptor"] == "delivery" and e["kind"] == "vehicle"]
    assert len(sec) == 1 and len(dlv) == 1 and sec[0]["id"] != dlv[0]["id"]
    assert sec[0]["entries"] == 2 and dlv[0]["entries"] == 1


def test_fence_climber_and_garage_tamperer_are_one_person():
    b, c = alerts("R3_perimeter_breach")[0], alerts("R4_tampering")[0]
    assert b["entity"] and b["entity"] == c["entity"]


def test_intrusion_sequence_is_one_critical_incident():
    r8 = alerts("R8_intrusion_sequence")
    assert len(r8) == 1 and r8[0]["severity"] == "critical"


def test_one_night_warning_per_intruder():
    night = [a for a in alerts("R1_night_person") if "03:" in a["time"]]
    assert len(night) == 1


def test_staff_never_flagged_as_unknown_person():
    for a in alerts("R1_night_person"):
        assert ENT[a["entity"]]["role"] == "unknown"


def test_security_van_never_alerts():
    sec = next(e for e in OUT["entities"] if e["descriptor"] == "security")
    assert not [a for a in OUT["alerts"] if a["entity"] == sec["id"]]


def test_cars_is_not_a_car():
    d, _ = parse_frame(frame("Employees walking to cars for lunch. Parking lot active."))
    assert [x["class"] for x in d] == ["employees"]


def test_emptying_is_not_empty():
    d, _ = parse_frame(frame("Employees leaving. Parking lot emptying."))
    assert [x["class"] for x in d] == ["employees"]


def test_make_model_implies_vehicle_type():
    d, _ = parse_frame(frame("A silver Honda Civic parked in the parking lot."))
    assert d and d[0]["class"] == "car" and d[0]["color"] == "silver"


def test_empty_frames_produce_no_detections():
    for text in ["Main gate empty. No objects visible.", "Garage area empty. The person is gone."]:
        assert parse_frame(frame(text))[0] == []


def test_synonyms_and_paraphrases():
    d, act = parse_frame(frame("A man scaling the north fence."))
    assert d[0]["class"] == "person" and "fence_climb" in act
    d, act = parse_frame(frame("An individual jiggling the garage door handle."))
    assert "tampering" in act


def test_index_query_by_time_object_entity():
    idx = FrameIndex()
    for pf, f in zip(OUT["detections"], OUT["frames"]):
        idx.add_frame(f, pf["detections"], [])
    assert len(idx.by_time("03:00", "04:00")) == 4
    assert len(idx.by_object("truck")) == 8
    assert len(idx.by_object("dog")) == 2
    intruder = alerts("R3_perimeter_breach")[0]["entity"]
    assert [f["frame_id"] for f in idx.by_entity(intruder)] == [8, 9, 10]


def test_every_alert_has_recommendation():
    assert all(a["recommendation"] for a in OUT["alerts"])


def test_low_battery_edge_triggered():
    eng = AlertEngine()
    f = {"time": "12:00", "zone": "garage", "frame_id": 1}
    telem = {"battery_pct": 15, "zone": "garage"}
    eng.check(f, [], [], Memory(), telem)
    eng.check({**f, "frame_id": 2}, [], [], Memory(), telem)
    assert len([a for a in eng.alerts if a["rule"] == "R7_low_battery"]) == 1


def test_two_separate_visitors_hours_apart_stay_separate():
    m = Memory()
    a = {"object": "unknown person", "class": "person", "kind": "person", "role": "unknown", "color": None,
         "make_model": None, "descriptor": None, "continues": False, "outside_fence": False,
         "zone": "main_gate", "time": "00:12", "frame_id": 1}
    b = {**a, "time": "03:40", "frame_id": 2}
    assert m.observe(a, [])["id"] != m.observe(b, [])["id"]


def test_scoring_harness_regression():
    import eval as ev
    dets, ents, al, _ = ev.run_v2()
    assert ev.score_detection(dets)["f1"] == 1.0
    assert ev.score_tracking(dets)["f1"] == 1.0
    assert ev.score_alerts(al)["f1"] == 1.0


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn(); print("PASS", fn.__name__)
        except Exception as e:
            failed += 1; print("FAIL", fn.__name__, repr(e))
    print(f"{len(fns)-failed} passed, {failed} failed")
