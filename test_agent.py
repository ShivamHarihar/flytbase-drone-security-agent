"""Behaviour tests for the agent (brief examples + edge cases)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from agent import run
from detect import parse_frame
from index import FrameIndex
from rules import AlertEngine
from memory import Memory

OUT = run()


def test_truck_logged_correctly():
    hits = [l for l in OUT["logs"] if "ford f150" in l["text"].lower()
            and l["zone"] == "garage"]
    assert any("12:00" in l["text"] for l in hits), "blue Ford F150 at garage 12:00 not logged"


def test_alert_at_midnight():
    hits = [a for a in OUT["alerts"] if a["zone"] == "main_gate"
            and a["time"].startswith("00:")]
    assert hits, "no alert at main gate around midnight"
    assert any(a["severity"] == "critical" for a in hits), "loitering should escalate to critical"


def test_repeat_entry_recognised():
    f150 = [e for e in OUT["entities"] if e["make_model"] == "Ford F150"]
    assert f150 and f150[0]["entries"] == 2, "F150 should be seen entering twice"
    assert f150[0]["first_seen"] == "08:15"


def test_perimeter_breach_critical():
    hits = [a for a in OUT["alerts"] if a["rule"] == "R3_perimeter_breach"]
    assert hits and hits[0]["severity"] == "critical"


def test_index_query_by_time():
    idx = FrameIndex()
    for f in OUT["frames"]:
        idx.add_frame(f, [], [])
    res = idx.by_time("03:00", "04:00")
    assert len(res) == 4  # 03:40, 03:41, 03:47, 03:53
    assert all("03:" in f["time"] for f in res)


def test_index_query_by_object():
    idx = FrameIndex()
    dets = []
    for f in OUT["frames"]:
        d, _ = parse_frame(f)
        dets.extend(d)
        idx.add_frame(f, d, [])
    res = idx.by_object("truck")
    assert len(res) >= 6, "all truck events should be queryable"
    res = idx.by_object("dog")
    assert len(res) == 2  # dog outside fence 13:00 + stray dog 22:10


def test_security_van_not_flagged_at_night():
    # the white security van is known staff vehicle; no night-vehicle alert
    hits = [a for a in OUT["alerts"] if a["rule"] == "R6_night_vehicle"
            and "security" in a["message"]]
    assert not hits


def test_empty_frames_produce_no_detections():
    d, _ = parse_frame({"description": "Main gate empty. No objects visible.",
                        "zone": "main_gate", "time": "12:00", "frame_id": 1})
    assert d == []


def test_low_battery_edge_triggered():
    eng = AlertEngine()
    frame = {"time": "12:00", "zone": "garage", "frame_id": 1}
    telem = {"battery_pct": 15, "zone": "garage"}
    eng.check(frame, [], [], Memory(), telem)
    eng.check({**frame, "frame_id": 2}, [], [], Memory(), telem)
    bat = [a for a in eng.alerts if a["rule"] == "R7_low_battery"]
    assert len(bat) == 1, "low battery should alert once per episode"
