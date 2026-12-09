"""Scenario generator: simulated drone video frames + telemetry.

Simulates a docked drone patrolling 'Maple Heights Business Park' over 24h.
Frames are text descriptions (as a VLM would caption them); telemetry is
position / altitude / battery, one record per frame.
"""

ZONES = {
    "main_gate": (19.07, 72.87),
    "garage": (19.071, 72.872),
    "parking_lot": (19.069, 72.869),
    "loading_dock": (19.072, 72.868),
    "perimeter_fence_north": (19.074, 72.871),
    "dock": (19.068, 72.866),
}

# (time, zone, description)
SCENARIO = [
    ("00:00", "dock", "Drone docked. Property quiet. No objects visible."),
    ("00:12", "main_gate", "A person standing near the main gate, facing the property."),
    ("00:18", "main_gate", "The same person still near the main gate, pacing slowly."),
    ("00:24", "main_gate", "The same person still near the main gate, looking at phone."),
    ("00:31", "main_gate", "Main gate empty. No objects visible."),
    ("01:05", "parking_lot", "Parking lot empty. Street light flickering."),
    ("02:20", "garage", "Garage door closed. No objects visible."),
    ("03:40", "perimeter_fence_north", "A person climbing the north perimeter fence."),
    ("03:41", "perimeter_fence_north", "The person is over the fence, inside the property, moving toward the garage."),
    ("03:47", "garage", "A person at the garage door, pulling the handle."),
    ("03:53", "garage", "Garage area empty. The person is gone."),
    ("04:10", "perimeter_fence_north", "Fence line clear. No objects visible."),
    ("05:45", "main_gate", "Sky brightening. Main gate empty."),
    ("06:30", "main_gate", "A white security van arrived at the main gate. Guard opened the gate."),
    ("07:05", "parking_lot", "Three employees walking from the parking lot toward the office."),
    ("07:20", "parking_lot", "A silver Honda Civic parked in the parking lot."),
    ("07:45", "parking_lot", "A red Toyota Corolla parked in the parking lot."),
    ("08:15", "main_gate", "A blue Ford F150 truck entered through the main gate."),
    ("08:16", "loading_dock", "The blue Ford F150 truck is at the loading dock. Two workers unloading boxes."),
    ("08:40", "loading_dock", "The blue Ford F150 truck leaving the loading dock."),
    ("08:42", "main_gate", "The blue Ford F150 truck exited through the main gate."),
    ("09:10", "parking_lot", "A delivery cyclist crossing the parking lot."),
    ("10:00", "loading_dock", "A white delivery van at the loading dock. One worker unloading parcels."),
    ("10:25", "loading_dock", "The white delivery van leaving the loading dock."),
    ("11:30", "parking_lot", "Employees walking to cars for lunch. Parking lot active."),
    ("12:00", "garage", "A blue Ford F150 truck spotted at the garage."),
    ("12:05", "garage", "The blue Ford F150 truck idling at the garage. Driver inside."),
    ("12:20", "garage", "The blue Ford F150 truck left the garage."),
    ("12:22", "main_gate", "The blue Ford F150 truck exited through the main gate."),
    ("13:00", "parking_lot", "Parking lot calm. A person walking a dog outside the fence."),
    ("14:15", "loading_dock", "A yellow forklift moving pallets at the loading dock."),
    ("15:30", "main_gate", "A black SUV waiting at the main gate. Gate opened after guard check."),
    ("15:45", "parking_lot", "The black SUV parked in the visitor slot in the parking lot."),
    ("16:30", "parking_lot", "The black SUV left the parking lot."),
    ("17:50", "parking_lot", "Employees leaving. Parking lot emptying."),
    ("18:40", "main_gate", "The white security van doing an evening round at the main gate."),
    ("19:30", "dock", "Drone returning to dock for charging. Property quiet."),
    ("20:15", "dock", "Drone docked, charging. No patrol."),
    ("21:00", "main_gate", "Main gate empty. Street lights on."),
    ("22:10", "parking_lot", "A stray dog crossing the parking lot."),
    ("23:05", "garage", "Garage door closed. No objects visible."),
    ("23:55", "main_gate", "Main gate empty. Property quiet."),
]


def frames():
    """Yield frame dicts: id, time (HH:MM), zone, description."""
    for i, (t, zone, desc) in enumerate(SCENARIO, start=1):
        yield {"frame_id": i, "time": t, "zone": zone, "description": desc}


def telemetry():
    """Yield telemetry per frame: position, altitude, battery."""
    battery = 100.0
    for f in frames():
        lat, lon = ZONES[f["zone"]]
        if f["zone"] == "dock":
            battery = min(100.0, battery + 45.0)
            alt = 0.0
        else:
            battery = max(5.0, battery - 1.8)
            alt = 35.0
        yield {
            "frame_id": f["frame_id"],
            "time": f["time"],
            "lat": lat,
            "lon": lon,
            "altitude_m": alt,
            "battery_pct": round(battery, 1),
            "zone": f["zone"],
        }
