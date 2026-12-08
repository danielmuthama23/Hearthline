# Hearthline: find the cold before the call

When the grid fails in winter, buildings lose heat at very different speeds (a mobile home in hours, old masonry in
days), and the people most at risk are often the ones who cannot call. Hearthline predicts **which buildings become
unsafe next**, ranks them by vulnerability and by how unlikely they are to ask for help, and routes welfare checks and
warming-centre help against each building's deadline.

![Hearthline operations map showing household risk tiers and welfare-check priorities](Map.png)

## Layout

```
backend/            Python engine + services (stdlib core; FastAPI, MCP only for the server layer)
  hearthline/
    thermal.py        per-building 1R1C physics, exact exponential stepping, wind infiltration
    risk.py           safe-window, silence index, tiers, priority
    dispatch.py       deadline-aware crew routing + escalation (never silently dropped)
    calibration.py    closed learning loop: a responder's /temp reading refits that building
    privacy.py        role-based redaction (responder / planner / public) + pseudonyms
    llm_briefing.py   AI layer: grounded LLM shift briefing with deterministic fallback
    mcp_server.py     MCP server (9 tools, 1 resource, 1 prompt)
    slack_app.py      Block Kit alerts, slash commands, signed-request verification
    github_ops.py     pseudonymised welfare-check issues + /temp webhook -> recalibration
    api.py            FastAPI: role-gated REST, Slack + GitHub endpoints, serves the dashboard
    sim.py            synthetic city + head-to-head benchmark vs reactive dispatch
  tests/              24 tests
frontend/
  simulator/          self-contained interactive demo (JS port of the engine)
  dashboard/          offline-first operations map served by the backend
tools/demo-video/     optional: scripts that produced the demo video
```

## Technologies and where they matter

| Tech | Role |
|---|---|
| **MCP** | Any MCP client asks "who is next, which crew, what if power returns in 6 h?" and gets structured, explainable answers. |
| **AI / LLM (Claude)** | Writes the shift briefing from computed facts. It never decides: it only sees pseudonymised facts, may not introduce numbers (every number is checked against the facts), and falls back to a template if the key, network or check fails. |
| **Slack** | `/hearthline top | plan | whatif <h> | why <id> | brief`, Block Kit alerts, HMAC-verified requests. |
| **GitHub** | One pseudonymised issue per welfare check; a `/temp 13.5` comment recalibrates that building; Actions CI. |
| **Open-Meteo** | Hourly temperature and wind forecast, with an offline fallback storm. |
| **FastAPI / Docker** | One service for the map, Slack and GitHub endpoints. |

## Run

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[server,dev]"
.venv/bin/python -m hearthline demo              # ranked list + benchmark vs reactive dispatch
HEARTHLINE_DEV=1 .venv/bin/python -m hearthline serve  # http://localhost:8000/?role=responder
.venv/bin/python -m hearthline mcp               # MCP server over stdio (see ../.mcp.json)
```
Or open `frontend/simulator/index.html` in a browser (no server). To run the tests, install the `dev` extra and use
`.venv/bin/python -m pytest -q`. Slack, GitHub and the LLM run in dry-run or template mode until you set the keys in
`.env` (copy `.env.example`). Docker: `docker compose up --build`.

## Results (simulation, honest version)

400 synthetic buildings, rolling grid failure, hidden true building physics Hearthline does not see. Reactive crews
start at hour 0, Hearthline crews at hour 4. Mean of 3 seeds, 24 h.

| Crews | Reached before breach (HL / reactive) | High-risk person-hours too cold | All person-hours too cold |
|---|---|---|---|
| 5 | 129 / 24 | **1,278** / 1,935 | 8,813 / **7,041** |
| 10 | 167 / 114 | **592** / 1,037 | 4,631 / **3,422** |
| 20 | 217 / 166 | **297** / 742 | **1,790** / 2,497 |

Hearthline reaches far more households in time and cuts exposure for the highest-risk residents at every crew level.
With scarce crews it leaves **more total person-hours** cold, because it spends crew time on silent, vulnerable
households instead of the many who phone. That is a triage trade-off, stated openly.

**Limits.** City, building physics and calling behaviour are synthetic; the reactive baseline is a modelled calling
pattern. Thresholds are planning parameters, not medical advice. Real use needs building data, a pilot, and local
validation; the calibration loop exists for that.
