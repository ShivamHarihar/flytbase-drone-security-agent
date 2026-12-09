"""Hand-labelled ground truth for the 42-frame patrol.

Labelled by reading each caption (not by running the agent): for every frame,
the objects that are really there (class, real-world identity), plus the alerts
a property owner would want. Used by eval.py to score v1 and v2.
"""
# frame_id -> [(class, identity)]
OBJECTS = {
    2: [("person", "loiterer")], 3: [("person", "loiterer")], 4: [("person", "loiterer")],
    8: [("person", "intruder")], 9: [("person", "intruder")], 10: [("person", "intruder")],
    14: [("van", "security_van"), ("guard", "guard")],
    15: [("employees", "employees")],
    16: [("car", "civic")], 17: [("car", "corolla")],
    18: [("truck", "f150")],
    19: [("truck", "f150"), ("workers", "workers")],
    20: [("truck", "f150")], 21: [("truck", "f150")],
    22: [("cyclist", "courier")],
    23: [("van", "delivery_van"), ("workers", "workers")],
    24: [("van", "delivery_van")],
    25: [("employees", "employees")],
    26: [("truck", "f150")], 27: [("truck", "f150")], 28: [("truck", "f150")], 29: [("truck", "f150")],
    30: [("person", "passerby"), ("dog", "walked_dog")],
    31: [("forklift", "forklift")],
    32: [("suv", "suv"), ("guard", "guard")],
    33: [("suv", "suv")], 34: [("suv", "suv")],
    35: [("employees", "employees")],
    36: [("van", "security_van")],
    40: [("dog", "stray_dog")],
}
# real number of separate vehicle visits (entries) per identity
ENTRIES = {"f150": 2, "security_van": 2, "delivery_van": 1, "suv": 1, "civic": 1, "corolla": 1, "forklift": 1}

# alerts a property owner needs: (rule family, frame_id)
ALERTS = [("R1", 2), ("R2", 4), ("R1", 8), ("R3", 8), ("R4", 10), ("R8", 10), ("R5", 26)]
# rule families a pipeline is allowed to raise (v1 has no R8)
