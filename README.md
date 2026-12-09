# DroneWatch - Drone Security Analyst Agent

Prototype for the FlytBase Agentic AI Engineer assignment. A docked drone
monitors a business park; the agent ingests simulated video (text captions)
and telemetry, logs objects and events, raises rule-based alerts, and indexes
every frame for query by time or object.

## Run the pipeline

    cd src && python3 agent.py      # writes ../data/agent_output.json

## Run the tests

    python3 -m pytest tests -q      # 9 behaviour tests

## Dashboard

Open `index.html` (also deployed via GitHub Pages): replay the 24-hour
patrol, watch logs and alerts stream in, query the frame index, and ask
follow-up questions against the agent's memory.

## Pipeline

    simulator (captions + telemetry)
        -> caption parser (objects, attributes, activity)
        -> entity memory (re-identification across frames)
        -> rule engine (7 alert rules)
        -> SQLite frame index (query by time / object)
