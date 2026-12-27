# Architecture

    Genie web page -> /api/chat (agent) --MCP--> /mcp --+
    Claude / Cursor / Inspector ------------MCP--> /mcp --+--> service.py --> Postgres / SQLite
    REST clients ---------------------------------> /api --+

One FastAPI process serves the REST API, the MCP server and the chat page.

| File | Role |
|---|---|
| `app/db.py` | Tables: restaurants, dishes, users, carts, confirmations, orders; dataset seeding |
| `app/service.py` | All business rules |
| `app/mcp_server.py` | Typed MCP tools, thin wrappers over the service |
| `app/genie.py` | Agent loop; acts only through MCP |
| `app/main.py` | REST routes, auth, MCP mount |

## Auth and isolation
Random bearer tokens, stored only as SHA-256 hashes; passwords use salted scrypt. Carts,
confirmations and orders are looked up by the token's user.

## Guardrails
- Diet and profile allergens are checked when adding to the cart, at preview and at placement.
- Limits stated in chat can only tighten the profile. Genie's code sets them, not the model.
- Restaurant descriptions are never returned by any tool, so injected text does not reach the model.
- Closed restaurants are refused.

## Confirmation
`preview_order` returns an ID tied to the user and a hash of restaurant, items, prices and address.
It expires after 5 minutes and works once. Above ₹2,000 the first `place_order` returns a second ID.
This lives in code because a model can be tricked or mistaken.

Genie's model is not given `place_order`. Code calls it only when the user's message is a clear yes.

## Ask or act
The prompt asks the model to offer choices when no dish is named and to ask one question when
a request is unclear. Placing an order always needs the user's yes, enforced in code.

## Order status
Computed from the time since placement (one step per minute), so no background worker is needed.

## Eval lesson
The first run scored 38/40. In one failure the agent answered "make it two" on an empty cart
without asking a question; the prompt was tightened. In the other, the city had no dessert at all,
so declining was right and the scoring script was corrected.
