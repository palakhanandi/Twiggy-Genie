# Twiggy Genie

Twiggy Genie is a food discovery and ordering application with personalized recommendations, a Gemini powered ordering assistant, shared group orders, and live order tracking.

## Features

- Account registration, login, logout, and single-use password reset by email
- Restaurant discovery, menu browsing, and server-enforced diet and allergen checks
- User cart, order preview and confirmation, order history, cancellation, and SSE tracking
- Personalized recommendations and frequently ordered dishes
- Shareable group ordering with participant-specific item ownership and organizer checkout
- Genie chat powered by Gemini and eight authenticated MCP tools
- Responsive lavender themed React interface

## Architecture

- `frontend/`: React 19, TypeScript, Vite, Tailwind CSS 4
- `backend/main.py`: FastAPI app, startup seeding, order stage worker, CORS, and MCP mount
- `backend/api.py`: authenticated REST endpoints
- `backend/core.py`: SQLAlchemy models, authentication, pricing, and commerce rules
- `backend/extras.py`: group orders, recommendations, and preference memory
- `backend/agent.py`: Gemini and MCP chat integration
- `data/`: restaurant, dish, and intent datasets

The backend uses SQLite by default and accepts PostgreSQL through `DATABASE_URL`. Startup creates missing tables and seeds restaurant and dish records. User, cart, order, conversation, and reset data use the configured database.

## Setup

Copy `.env.example` to `.env`, then configure the values. Keep `.env` private and out of source control. The backend loads the repository root `.env` for local runs; actual process environment variables take precedence.

For Gmail password reset, set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME`, `SMTP_PASSWORD` to a Google App Password, `SMTP_FROM_EMAIL`, and `FRONTEND_URL` to the browser origin that serves the React app. Reset links expire in 30 minutes. Requests are limited per email address.

### Start the backend

```powershell
cd backend
venv\Scripts\python.exe -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

If you do not have the project virtual environment, create one and install dependencies:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API health endpoint is `GET /health`; interactive API docs are at `/docs`.

### Start the frontend

```powershell
cd frontend
npm install
npm run dev
```

Set `VITE_API_URL` to the backend origin if it is not `http://localhost:8000`. Set the backend `CORS_ORIGINS` to the frontend origin(s).

## Main REST endpoints

- Accounts: `POST /api/register`, `/api/login`, `/api/logout`
- Password reset: `POST /api/password/forgot`, `POST /api/password/reset`
- Profile: `GET/PUT /api/profile`
- Restaurants and menus: `GET /api/restaurants`, `/api/restaurants/{id}/menu`
- Cart: `GET/PUT /api/cart`
- Orders: `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/events`
- Group orders: `POST /api/groups`, `GET /api/groups/{id}`, `PUT /api/groups/{id}/items`, `POST /api/groups/{id}/preview`, `POST /api/groups/{id}/order`
- Recommendations and usuals: `GET /api/recommendations`, `GET/DELETE /api/preferences`
- Genie: `POST/DELETE /api/chat` (chat uses server-sent events)

## MCP tools

The authenticated Streamable HTTP server is mounted at `/mcp` and exposes `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`. Every tool uses the same database and commerce rules as REST.

## Tests and build

From the repository root:

```powershell
backend\venv\Scripts\python.exe -m pytest backend\test_app.py -q
cd frontend
npm run build
```

## Deployment

The root Dockerfile starts FastAPI on `$PORT`. Configure a persistent `DATABASE_URL`, a stable high entropy `JWT_SECRET`, `GEMINI_API_KEY`, production `CORS_ORIGINS`, and the SMTP/`FRONTEND_URL` settings on the backend. Build the Vite app with `VITE_API_URL` set to the deployed backend origin. Deployment files are present but a live deployment is not verified by this repository.

## Current limitations

- Restaurant and dish descriptions and dedicated image assets are not part of the supplied dataset. The frontend uses cuisine-matched stock food photography and does not invent menu descriptions.
- Restaurant search returns open restaurants only; closed restaurants are not available in the current search API response.
- Live Gemini, Gmail delivery, and deployed hosting require valid external credentials and have not been exercised by the automated test suite.
