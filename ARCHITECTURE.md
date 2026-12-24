# Twiggy Genie – System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food ordering platform that allows users to discover restaurants, explore menus, manage carts, place orders, track deliveries, and receive personalized food recommendations through a conversational AI interface.

The system combines a React frontend, FastAPI backend, Gemini AI agent, and Model Context Protocol (MCP) tools.

The architecture follows a modular design in which business logic is centralized and shared between REST APIs and MCP tools.

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| AI Model | Google Gemini API |
| AI Tool Integration | Model Context Protocol (MCP) |
| Communication | REST API, Server-Sent Events (SSE) |
| Authentication | JWT-based authentication |
| Database | Configured relational database |
| Deployment | Vercel (Frontend), Railway (Backend) |

## 3. High-Level Architecture

```text
                 USER
                  |
                  v
       React Frontend (App.tsx)
                  |
                  v
          FastAPI Backend
                  |
       +----------+-----------+
       |          |           |
       v          v           v
    api.py     agent.py    main.py
       |          |           |
       |          v           |
       |      Gemini AI       |
       |          |           |
       |          v           |
       |       MCP Tools      |
       |          |           |
       +----------+-----------+
                  |
                  v
               core.py
                  |
          Database / Models
                  |
       +----------+-----------+
       |          |           |
       v          v           v
   Commerce    Safety      Order Logic
                  |
                  v
             extras.py
                  |
       Groups / Memory / Recommendations
```

## 4. Backend Module Responsibilities

### 4.1 core.py – Core Business Logic

The central business logic layer.

Responsibilities:
- Database models and data operations.
- Restaurant and menu data management.
- Database seeding.
- Cart management.
- Order creation and processing rules.
- Commerce validation.
- User and order-related business rules.
- Safety and purchase validation.
- Budget and time-limit enforcement.

Both REST API routes and MCP tools use this module to maintain consistent business rules.

### 4.2 main.py – Application Entry Point

Responsible for application initialization and background processing.

Responsibilities:
- FastAPI application initialization.
- Application lifecycle management.
- Evaluation token handling.
- MCP server initialization and tool registration.
- Chat streaming endpoints.
- Background order-processing worker.
- Health-check endpoint.

The order worker runs on a five-second processing interval.

**Deployment constraint:** Run a single application process while the in-process order worker is enabled. Multiple workers or replicas must not independently execute the same order-processing loop.

### 4.3 api.py – REST API Layer

Handles HTTP communication between the frontend and backend.

Responsibilities:
- User registration and login.
- Authentication and user profile operations.
- Restaurant and menu endpoints.
- Cart operations.
- Order placement and management.
- Group-order endpoints.
- Order status and tracking.
- Server-Sent Events for live order updates.

REST endpoints delegate business operations to `core.py`.

### 4.4 agent.py – AI Agent

Implements the conversational AI workflow using Gemini.

Responsibilities:
- Interpret natural-language food requests.
- Understand user preferences.
- Identify budget and time constraints.
- Call MCP tools through the in-process MCP interface.
- Generate conversational responses.
- Handle tool results and errors.
- Maintain conversation context.

Budget and time constraints stated in chat are parsed and stored per user. They are enforced through `core.check` until the user starts a new chat.

The AI model does not directly execute purchases.

### 4.5 extras.py – Additional Features

Contains supplementary application functionality.

Responsibilities:
- Group ordering.
- User preference memory.
- Personalized food recommendations.
- Supporting recommendation and personalization logic.

### 4.6 frontend/src/App.tsx – Frontend Application

The React application provides the user interface.

Responsibilities:
- Authentication and account access.
- Restaurant discovery.
- Menu browsing.
- Cart management.
- AI-powered chat.
- Group ordering.
- Order placement.
- Live order tracking.
- User preferences and account management.

The frontend communicates with the backend through REST APIs and streaming connections.

## 5. AI and MCP Integration

Twiggy Genie uses Gemini as its conversational intelligence layer and MCP for structured tool execution.

### Workflow

1. The user submits a natural-language request.
2. The frontend sends the request to the backend.
3. `agent.py` processes the request using Gemini.
4. Gemini determines which MCP tools are required.
5. The agent invokes the relevant tools through the in-process MCP interface.
6. MCP tools execute operations using shared business logic in `core.py`.
7. Tool results are returned to the AI agent.
8. Gemini generates a user-friendly response.
9. The frontend displays the response.

The AI agent can assist with restaurant discovery, menu selection, cart operations, and order-related interactions.

**Purchase protection:** The AI agent cannot independently bypass purchase confirmation requirements.

## 6. Purchase Confirmation and Security

Purchases require a single-use confirmation ID.

Confirmation requirements:
- Confirmation ID must be associated with the authenticated user.
- Confirmation ID must be bound to the corresponding cart.
- Confirmation must expire after five minutes.
- Confirmation must be consumed only once.
- Cart contents must be validated before purchase.
- Prices and item availability must be revalidated.
- Order creation and confirmation consumption should be atomic.

These controls help prevent unauthorized purchases, duplicate orders, and replay attacks.

## 7. Budget and Time Constraints

Users can specify spending budgets and delivery-time preferences through natural-language chat.

The system:
1. Parses budget and time constraints in `agent.py`.
2. Stores the constraints per user and chat session.
3. Enforces them through `core.check`.
4. Rejects operations that violate the configured limits.
5. Resets the applicable limits when a new chat begins.

Constraints are enforced by backend logic rather than relying solely on AI instructions.

## 8. Order Processing

The order-processing worker operates at a five-second interval.

Responsibilities:
- Check pending orders.
- Process eligible order transitions.
- Update order statuses.
- Maintain order lifecycle consistency.

Only one worker should process a given order transition.

For future horizontal scaling, a dedicated worker service with database-backed locking or a job queue should replace the in-process worker.

## 9. Real-Time Order Tracking

Twiggy Genie uses Server-Sent Events (SSE) for live order updates.

**Endpoint:**

```http
GET /api/orders/{id}/events
```

Workflow:
1. The frontend subscribes to the order event stream.
2. The backend verifies access to the requested order.
3. Order status updates are streamed to the frontend.
4. The frontend updates the tracking interface.
5. The client can reconnect if the connection is interrupted.

## 10. Deployment Architecture

```text
               Internet
                  |
                  v
          Vercel Frontend
                  |
                  v
          Railway Backend
                  |
          +-------+-------+
          |               |
          v               v
      FastAPI          Gemini API
          |
     +----+-----+
     |          |
     v          v
  Database   MCP Tools
     |
     v
 Order Processing
```

### Frontend Deployment
- Platform: Vercel
- Framework: React + Vite
- Backend URL configured through `VITE_API_URL`.

### Backend Deployment
- Platform: Railway
- Framework: FastAPI
- Application server: Uvicorn.
- Port: Dynamically obtained from Railway's `PORT` environment variable.
- CORS configured to allow the deployed frontend origin.

### Environment Configuration

Environment variables are used for:
- Database connection.
- Gemini API credentials.
- JWT authentication secret.
- Frontend URL.
- CORS origins.
- External service credentials.

Sensitive values must never be committed to GitHub or exposed in frontend code.

## 11. Reliability and Scalability Considerations

The architecture incorporates the following reliability principles:

- Centralized business logic.
- Backend-enforced security and validation.
- Single-use purchase confirmation.
- Database-backed order persistence.
- Consistent REST and MCP operations.
- Controlled background processing.
- Real-time order status updates.

Future improvements include:
- Separate background worker deployment.
- Database transactions and atomic operations.
- Idempotency keys for order creation.
- Distributed locking for order processing.
- SSE reconnection and event recovery.
- Structured logging and monitoring.
- Automated integration and security testing.

## 12. Design Principles

Twiggy Genie follows these architectural principles:

1. **Separation of Concerns:** Each module has a clearly defined responsibility.
2. **Single Source of Truth:** Shared business logic resides in `core.py`.
3. **Security by Design:** Authentication, validation, and purchase confirmation are enforced by the backend.
4. **AI-Assisted Interaction:** Gemini handles natural-language understanding while application logic controls actual operations.
5. **Extensibility:** New MCP tools and application features can be added without duplicating core business rules.
6. **Reliability:** Order processing and data operations are designed to maintain consistent application state.

## 13. Conclusion

Twiggy Genie combines conversational AI, structured tool execution, centralized business logic, and real-time order tracking to create an intelligent food-ordering experience.

Its modular architecture separates frontend interaction, API communication, AI orchestration, business rules, and supplementary services. This provides a foundation for future improvements in security, scalability, reliability, and personalization.
