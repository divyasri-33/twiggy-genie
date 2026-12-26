# Twiggy Commerce API

    pip install -r requirements.txt
    uvicorn app.main:app
    pytest

Test token: `POST /api/eval/token` with `{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}`.

Assumptions: travel at 20 km/h; address defaults to the city's restaurant centroid; hours are IST;
no delivery fee; budget is a warning (`over_budget`), not a hard limit.

Not built yet: MCP server, Genie web app, evals, deployment, ARCHITECTURE.md.
