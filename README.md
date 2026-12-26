# Twiggy Commerce API

    pip install -r requirements.txt
    uvicorn app.main:app
    pytest

Test token: `POST /api/eval/token` with `{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}`.

Assumptions: travel at 20 km/h; address defaults to the city's restaurant centroid; hours are IST;
no delivery fee; budget is a warning (`over_budget`), not a hard limit.

Not built yet: Evals, deployment, ARCHITECTURE.md.

## MCP server

Streamable HTTP at `/mcp`. Send `Authorization: Bearer <token>`; get a token from `POST /api/eval/token`.

Try it with MCP Inspector (needs Node.js): `npx @modelcontextprotocol/inspector`, choose
Streamable HTTP, URL `http://127.0.0.1:8000/mcp`, and add the token as a bearer token.

## Genie chat

Set `LLM_API_KEY` (Google AI Studio), start the server and open `http://127.0.0.1:8000`.
Optional: `LLM_URL`, `LLM_MODEL` (any OpenAI-compatible API), `GENIE_MCP_URL` if not on port 8000.
The model has no `place_order` tool: code places the order only after the user types yes.

## Eval results

`EVAL_TIME=12:30`, then `python eval/run_evals.py`.

Intents run: 40
Task success: 38/40
Intents with constraint violations: 0
Average tool calls: 4.1
Average latency: 16.3 s (rate-limit waits excluded)
Average tokens: 12003 in, 182 out
Cost: ₹0 (free tier)

Failures:
- #25 "make it two": no clarifying question
- #34 "a dessert under 150": no preview
