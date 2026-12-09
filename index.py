"""Frame index: every frame stored and queryable by time range or object.

Uses SQLite (the brief's suggestion of 'a database or search tool'). In a
production system this slot would hold a vector store with frame embeddings;
here captions are indexed with SQL LIKE + an FTS-style token table.
"""
import sqlite3


class FrameIndex:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE frames (frame_id INTEGER PRIMARY KEY, time TEXT, "
            "zone TEXT, description TEXT)")
        self.db.execute(
            "CREATE TABLE detections (frame_id INTEGER, object TEXT, kind TEXT, "
            "color TEXT, make_model TEXT, zone TEXT, time TEXT, role TEXT, entity_id TEXT)")
        self.db.execute(
            "CREATE TABLE alerts (frame_id INTEGER, severity TEXT, message TEXT, "
            "rule TEXT, time TEXT, zone TEXT, recommendation TEXT)")

    def add_frame(self, frame, detections, alerts):
        self.db.execute("INSERT INTO frames VALUES (?,?,?,?)",
                        (frame["frame_id"], frame["time"], frame["zone"],
                         frame["description"]))
        for d in detections:
            self.db.execute("INSERT INTO detections VALUES (?,?,?,?,?,?,?,?,?)",
                            (d["frame_id"], d["object"], d["kind"], d["color"],
                             d["make_model"], d["zone"], d["time"], d.get("role"), d.get("entity_id")))
        for a in alerts:
            self.db.execute("INSERT INTO alerts VALUES (?,?,?,?,?,?,?)",
                            (a["frame_id"], a["severity"], a["message"],
                             a["rule"], a["time"], a["zone"], a.get("recommendation")))
        self.db.commit()

    def by_time(self, start, end):
        cur = self.db.execute(
            "SELECT * FROM frames WHERE time BETWEEN ? AND ? ORDER BY time",
            (start, end))
        return self._frames(cur)

    def by_object(self, term):
        cur = self.db.execute(
            "SELECT DISTINCT f.* FROM frames f JOIN detections d "
            "ON f.frame_id = d.frame_id WHERE d.object LIKE ? ORDER BY f.time",
            (f"%{term.lower()}%",))
        return self._frames(cur)

    def search_text(self, term):
        cur = self.db.execute(
            "SELECT * FROM frames WHERE lower(description) LIKE ? ORDER BY time",
            (f"%{term.lower()}%",))
        return self._frames(cur)

    def alerts(self, severity=None):
        if severity:
            cur = self.db.execute(
                "SELECT * FROM alerts WHERE severity=? ORDER BY time", (severity,))
        else:
            cur = self.db.execute("SELECT * FROM alerts ORDER BY time")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def all_frames(self):
        return self._frames(self.db.execute("SELECT * FROM frames ORDER BY time"))

    @staticmethod
    def _frames(cur):
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def by_entity(self, entity_id):
        cur = self.db.execute(
            "SELECT DISTINCT f.* FROM frames f JOIN detections d ON f.frame_id = d.frame_id "
            "WHERE d.entity_id = ? ORDER BY f.time", (entity_id,))
        return self._frames(cur)

    def by_zone(self, zone):
        return self._frames(self.db.execute(
            "SELECT * FROM frames WHERE zone = ? ORDER BY time", (zone,)))
