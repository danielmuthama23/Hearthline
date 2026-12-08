# Frontend

* `simulator/index.html`: self-contained interactive simulator (no build step, no server). A JavaScript port of the
  backend engine (thermal model, silence index, deadline-aware dispatch, benchmark vs reactive dispatch) with the map,
  building detail, recalibration loop, and Slack/GitHub/MCP previews. Open it in any browser.
* `dashboard/index.html`: the operations map served by the backend at `/`. Offline-first: no CDN or map tiles,
  because regional outages often take the internet down. Talks to `/api/risk`; role comes from an API key.
