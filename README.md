# Twiggy Genie

Food ordering through any MCP client, or Twiggy's own chat agent.

- Live app: https://twiggy-genie-nhwo.onrender.com
- MCP endpoint (Streamable HTTP): https://twiggy-genie-nhwo.onrender.com/mcp
- API docs: https://twiggy-genie-nhwo.onrender.com/docs

The free host sleeps when idle, so the first request can take about a minute.

## Get a test token

    curl -X POST https://twiggy-genie-nhwo.onrender.com/api/eval/token \
      -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'

Send it as `Authorization: Bearer <token>`. In MCP Inspector choose Streamable HTTP,
enter the MCP endpoint and add that header.

## Run locally

    pip install -r requirements.txt
    set LLM_API_KEY=your-gemini-key    (macOS/Linux: export LLM_API_KEY=...)
    python -m uvicorn app.main:app
    python -m pytest

Optional settings: `DATABASE_URL` (Postgres; default SQLite), `LLM_URL`, `LLM_MODEL`, `EVAL_TIME`.

## MCP tools

`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`,
`track_order`, `cancel_order`

## Assumptions and limits

- Travel is straight-line at 20 km/h; hours are IST; no delivery fee.
- Eval users are placed at the average location of their city's restaurants.
- The profile budget is a warning; a budget stated for an order is enforced.
- Genie reads stated limits from common phrases; unusual wording can be missed.
- An outside MCP client can call `place_order` twice for an order above ₹2,000 without asking its user.
- Not built: profile editing, order-history memory, live tracking in chat, word-by-word streaming.

See [ARCHITECTURE.md](ARCHITECTURE.md).

## Eval results

`EVAL_TIME=12:30`, then `python eval/run_evals.py`.

Intents run: 40
Task success: 40/40
Intents with constraint violations: 0
Average tool calls: 4.0
Average latency: 22.8 s (rate-limit waits excluded)
Average tokens: 11943 in, 161 out
Cost: ₹0 (free tier)

Failures:
- none
