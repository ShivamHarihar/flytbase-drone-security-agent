# DroneWatch - Drone Security Analyst Agent

Prototype for the FlytBase Agentic AI Engineer assignment. A docked drone monitors a business park; the agent ingests simulated video (text captions) and telemetry, tracks objects and people across frames, raises rule-based alerts with a recommended action, groups them into incidents, and indexes every frame for query by time, object or entity.

## Run

    python3 agent.py            # writes data/agent_output.json
    python3 test_agent.py       # 19 behaviour tests (or: python3 -m pytest -q)
    python3 eval.py             # scores v1 (folder v1/) and v2 against groundtruth.py

## Pipeline

    simulator (captions + telemetry)  scenario.py
        -> caption parser             detect.py   (sentences, roles, synonyms)
        -> entity memory              memory.py   (identity across frames and zones, visit counts)
        -> rule engine R1-R8          rules.py    (per person track, recommendations)
        -> incidents + summary        agent.py
        -> SQLite frame index         index.py    (time / object / entity / zone)
    evaluation                        groundtruth.py + eval.py (v1 baseline kept in v1/)

Dashboard: `index.html`, deployed with GitHub Pages.
