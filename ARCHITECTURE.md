# Architecture
- core.py: models, seeding, and every commerce and safety rule. REST and MCP both call it.
- main.py: eval token, MCP tools, chat stream, order worker (5 s tick).
- api.py: REST routes. agent.py: Gemini loop calling /mcp in-process.

Purchases need a single-use, 5-minute confirmation ID bound to user and cart. The model has no
Run one server process, or several workers will each run the order ticker.
Frontend: frontend/src/App.tsx (React). Chat-stated budget and time limits are parsed in agent.py, stored per user and enforced by core.check until New chat.
extras.py: group orders, preference memory, recommendations. Order status streams from /api/orders/{id}/events.
