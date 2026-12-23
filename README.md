# E-commerce Backend API

A production-oriented asynchronous REST API for an e-commerce platform, built with **Python, FastAPI, PostgreSQL, SQLAlchemy 2.0, and Redis**.

The project focuses on backend engineering practices used in real-world applications: asynchronous database access, authentication, role-based authorization, refresh-token lifecycle management, inventory management, transaction safety, rate limiting, structured logging, automated testing, and containerized deployment.

[![Python](https://img.shields.io/badge/Python-3.14-blue?logo=python)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.139-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql)](https://www.postgresql.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)](https://www.sqlalchemy.org/)
[![Redis](https://img.shields.io/badge/Redis-8-DC382D?logo=redis)](https://redis.io/)
[![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker)](https://www.docker.com/)

## Project Highlights

- **316 passing automated tests**
- **95% overall test coverage**
- Fully asynchronous FastAPI endpoints and SQLAlchemy database operations.
- JWT access-token authentication with configurable expiration.
- Opaque refresh tokens with database-backed rotation, revocation, and token-family replay detection.
- Database-backed role-based access control.
- Argon2id password hashing with legacy bcrypt hash migration.
- Redis-backed authentication rate limiting.
- Transaction-safe cart and order operations.
- Inventory validation and stock restoration on order cancellation.
- Standardized API errors using RFC 9457 Problem Details.
- Structured request logging and request ID tracing.
- HTTP security headers and configurable CORS.
- PostgreSQL migrations with Alembic.
- Docker-based development and production configurations.
- GitHub Actions CI workflow with linting, formatting, migration checks, and automated tests.

*Test and coverage figures represent the latest verified local test run.*

## Live Deployment

The API is deployed and publicly accessible.

| Resource | Link |
| :--- | :--- |
| **Live API** | https://ecommerce-backend-api-bmc8.onrender.com |
| **Swagger UI** | https://ecommerce-backend-api-bmc8.onrender.com/docs |
| **ReDoc** | https://ecommerce-backend-api-bmc8.onrender.com/redoc |
| **OpenAPI Schema** | https://ecommerce-backend-api-bmc8.onrender.com/openapi.json |
| **Liveness Check** | https://ecommerce-backend-api-bmc8.onrender.com/health/live |
| **Readiness Check** | https://ecommerce-backend-api-bmc8.onrender.com/health/ready |

### Deployment Stack

- **Application Hosting:** Render (Docker)
- **Database:** Neon Serverless PostgreSQL
- **Rate Limiting / Cache:** Upstash Redis

The application uses environment-based configuration for deployment, with database migrations managed through Alembic.

## Architecture

The application follows a layered architecture that separates HTTP handling, business logic, database access, and persistence.

```mermaid
flowchart TB
    Client["API Client"]

    subgraph Application["FastAPI Application"]
        Middleware["Middleware<br/>Request Logging · Security Headers · CORS"]
        Router["API v1 Routers"]
        Dependencies["Dependencies<br/>Authentication · Authorization · DB Session"]
        Services["Service Layer<br/>Business Logic · Transaction Orchestration"]
        Repositories["Repository Layer<br/>Async Database Queries"]
        RateLimit["Rate Limit Service"]

        Middleware --> Router
        Router --> Dependencies
        Dependencies --> Services
        Services --> Repositories
        Dependencies --> RateLimit
    end

    ORM["SQLAlchemy 2.0 Async ORM"]
    PostgreSQL[("PostgreSQL")]
    Redis[("Redis<br/>Rate Limit Storage")]

    Client -->|"HTTP / JSON"| Middleware
    Repositories --> ORM
    ORM --> PostgreSQL
    RateLimit -->|"Atomic Lua Script"| Redis
```

### Authentication Flow

```mermaid
sequenceDiagram
    autonumber

    actor User
    participant API as FastAPI Auth API
    participant Service as Auth Service
    participant DB as PostgreSQL
    participant Protected as Protected API

    rect rgb(230, 245, 255)
        Note over User,DB: 1. Login
        User->>API: POST /auth/login (email, password)
        API->>Service: authenticate_user()
        Service->>DB: Retrieve user
        DB-->>Service: User record
        Service->>Service: Verify password
        Service->>Service: Generate JWT access token
        Service->>Service: Generate opaque refresh token
        Service->>DB: Store SHA-256 refresh token hash
        Service->>DB: Commit transaction
        API-->>User: Access token + Refresh token
    end

    rect rgb(235, 250, 235)
        Note over User,Protected: 2. Access Protected Resources
        User->>Protected: Request with Bearer access token
        Protected->>Protected: Validate JWT and user
        Protected-->>User: Protected resource response
    end

    rect rgb(255, 248, 230)
        Note over User,DB: 3. Refresh Token Rotation
        User->>API: POST /auth/refresh (refresh token)
        API->>Service: rotate_refresh_token()
        Service->>Service: SHA-256 hash presented token
        Service->>DB: Find token and acquire family/row locks
        DB-->>Service: Token record
        Service->>Service: Validate expiry, revocation and user status
        Service->>Service: Generate replacement token
        Service->>DB: Store replacement hash in same family
        Service->>DB: Revoke old token and link replacement
        Service->>DB: Commit transaction
        API-->>User: New access token + new refresh token
    end

    rect rgb(255, 235, 235)
        Note over User,DB: 4. Refresh Token Reuse Detection
        User->>API: Submit previously rotated refresh token
        API->>Service: rotate_refresh_token()
        Service->>DB: Detect replaced_by_id
        Service->>DB: Revoke entire token family
        Service->>DB: Commit security action
        API-->>User: 401 Unauthorized
    end

    rect rgb(245, 235, 255)
        Note over User,DB: 5. Logout
        User->>API: POST /auth/logout (refresh token)
        API->>Service: revoke_refresh_token()
        Service->>DB: Revoke token (and family if previously rotated)
        Service->>DB: Commit transaction
        API-->>User: 204 No Content
    end
```

### Main architectural responsibilities

| Layer | Responsibility |
|---|---|
| API | HTTP routes, request handling, and response schemas |
| Dependencies | Authentication, authorization, database access, and rate limiting |
| Services | Business rules and transaction orchestration |
| Repositories | Asynchronous database queries and persistence |
| Models | SQLAlchemy ORM entities |
| Schemas | Pydantic request and response validation |
| Core | Configuration, security, logging, and Redis client |
| Middleware | Request tracing, security response headers, and CORS |
| Migrations | Database schema versioning through Alembic |

## Technology Stack

| Category | Technologies |
|---|---|
| Language | Python 3.14 |
| API Framework | FastAPI |
| Database | PostgreSQL 18 |
| ORM | SQLAlchemy 2.0 Async ORM |
| Database Migrations | Alembic |
| Validation | Pydantic v2 |
| Authentication | JWT access tokens, opaque refresh tokens |
| Password Hashing | Argon2id, bcrypt compatibility |
| Authorization | Database-backed RBAC |
| Rate Limiting | Redis, atomic Lua script |
| Logging | Structlog |
| Testing | Pytest, HTTPX, pytest-cov |
| Code Quality | Ruff |
| Containerization | Docker, Docker Compose |
| CI | GitHub Actions |

## Features

### Authentication and Security

- User registration and login.
- JWT Bearer access-token authentication.
- Opaque refresh tokens with configurable expiration.
- Refresh-token rotation and token-family tracking.
- SHA-256 hashing of refresh tokens before database storage.
- Detection of previously rotated refresh-token reuse, with token-family revocation.
- Refresh-token revocation through logout.
- Secure password hashing using Argon2id.
- Automatic upgrade of legacy bcrypt password hashes after successful authentication.
- Active-user validation during login and refresh.
- Database-backed role-based authorization.
- Protected administrative order operations.
- Redis-backed authentication rate limiting.
- Configurable CORS.
- Security response headers.
- Request ID generation and structured request logging.
- Environment-based application configuration.

### Product and Category Management

- Create, retrieve, update, and delete products.
- Create, retrieve, update, and delete categories.
- Product and category validation.
- Product listing and filtering support.

### Shopping Cart

- Retrieve and clear a user's cart.
- Add products to the cart.
- Update cart item quantities.
- Remove cart items.
- Validate requested quantities against available inventory.
- Maintain user-specific cart ownership.

### Order Management

- Create orders from cart contents.
- Retrieve user orders.
- Retrieve individual orders with ownership checks.
- Administrative order listing.
- Administrative order status updates.
- Cancel eligible orders.
- Restore inventory when an order is cancelled.
- Transaction-aware order and inventory operations.

### API Error Handling

The API uses **RFC 9457 Problem Details** for standardized error responses.

Errors are represented with consistent fields such as:

- `type`
- `title`
- `status`
- `detail`
- `instance`

This provides a predictable error contract for API clients.

### Rate Limiting

Authentication endpoints use Redis-backed rate limiting.

The implementation uses an atomic Lua script with a weighted two-bucket sliding-window approximation. Redis server time is used for consistent time calculations across application instances.

Rate limits are configurable through environment variables.

## Authentication and Token Lifecycle

The API uses a short-lived JWT access token and a longer-lived opaque refresh token.

### Token Configuration

| Setting | Description | Default |
|---|---|---|
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime | 30 minutes |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh-token lifetime | 7 days |

### Authentication Flow

1. Register or log in using the authentication endpoints.
2. Login returns an access token and a refresh token.
3. Send the access token as a Bearer token when accessing protected endpoints.
4. When the access token expires, submit the refresh token to `POST /api/v1/auth/refresh`.
5. A successful refresh rotates the refresh token and returns a new access-token and refresh-token pair.
6. Submit the current refresh token to `POST /api/v1/auth/logout` to revoke it.

### Refresh-Token Security Controls

- Refresh tokens are generated using cryptographically secure randomness.
- Only SHA-256 hashes of refresh tokens are stored in PostgreSQL; the raw refresh token is returned to the client.
- Refresh tokens are grouped into token families to track successive rotations.
- Reuse of a previously rotated token triggers revocation of its token family.
- Refresh-token records are locked during rotation to prevent simultaneous consumption of the same token.
- Inactive users cannot obtain new tokens through refresh operations.
- Refresh and logout endpoints use Redis-backed rate limiting.

**Client security:** Store refresh tokens securely and do not expose them in URLs, logs, or browser-accessible storage. Logout revokes the refresh token; an already-issued access token remains valid until its expiration because the application does not currently implement access-token revocation.

## Database Design

The database includes the following main entities:

- Users
- Roles
- User roles
- Refresh tokens
- Categories
- Products
- Carts
- Cart items
- Orders
- Order items

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : contains
    USERS ||--o{ REFRESH_TOKENS : owns
    USERS ||--o{ CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : referenced
    CATEGORIES ||--o{ PRODUCTS : categorizes
    USERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : referenced
    REFRESH_TOKENS ||--o| REFRESH_TOKENS : replaces

    USERS {
        uuid id PK
        string email
        string hashed_password
        boolean is_active
    }

    ROLES {
        uuid id PK
        string name
        string description
    }

    USER_ROLES {
        uuid user_id PK, FK
        uuid role_id PK, FK
        datetime assigned_at
    }

    REFRESH_TOKENS {
        uuid id PK
        uuid user_id FK
        string token_hash
        uuid family_id
        datetime expires_at
        datetime revoked_at
        uuid replaced_by_id FK
        datetime created_at
    }

    CATEGORIES {
        uuid id PK
        string name
        string slug
    }

    PRODUCTS {
        uuid id PK
        string name
        decimal price
        integer stock
        uuid category_id FK
    }

    CARTS {
        uuid id PK
        uuid user_id FK
    }

    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        uuid product_id FK
        integer quantity
    }

    ORDERS {
        uuid id PK
        uuid user_id FK
        string status
    }

    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        uuid product_id FK
        integer quantity
        decimal unit_price
    }
```

Database schema changes are managed through Alembic migrations.

## API Reference

Interactive API documentation is available through Swagger UI and ReDoc when the application is running.

- Swagger UI: `/docs`
- ReDoc: `/redoc`
- OpenAPI schema: `/openapi.json`

### Health Checks

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application and dependency health |
| GET | `/health/live` | Liveness check |
| GET | `/health/ready` | Readiness check |

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/auth/register` | Register a user |
| POST | `/api/v1/auth/login` | Authenticate and obtain an access/refresh token pair |
| POST | `/api/v1/auth/refresh` | Rotate a refresh token and obtain a new token pair |
| POST | `/api/v1/auth/logout` | Revoke the supplied refresh token |

### Categories

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/categories` | List categories |
| POST | `/api/v1/categories` | Create a category |
| GET | `/api/v1/categories/{category_id}` | Retrieve a category |
| PATCH | `/api/v1/categories/{category_id}` | Update a category |
| DELETE | `/api/v1/categories/{category_id}` | Delete a category |

### Users

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/users/me` | Retrieve the authenticated user's profile |

### Products

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/products` | List products |
| POST | `/api/v1/products` | Create a product |
| GET | `/api/v1/products/{product_id}` | Retrieve a product |
| PATCH | `/api/v1/products/{product_id}` | Update a product |
| DELETE | `/api/v1/products/{product_id}` | Delete a product |

### Shopping Cart

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/cart` | Retrieve the current user's cart |
| DELETE | `/api/v1/cart` | Clear the cart |
| POST | `/api/v1/cart/items` | Add an item |
| PATCH | `/api/v1/cart/items/{cart_item_id}` | Update an item |
| DELETE | `/api/v1/cart/items/{cart_item_id}` | Remove an item |

### Orders

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/orders` | List the current user's orders |
| POST | `/api/v1/orders` | Create an order |
| GET | `/api/v1/orders/{order_id}` | Retrieve an order |
| POST | `/api/v1/orders/{order_id}/cancel` | Cancel an eligible order |

### Administrative Orders

These endpoints require the appropriate administrative role.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/orders/admin` | List orders for administration |
| PATCH | `/api/v1/orders/{order_id}/status` | Update an order's status |

## Project Structure

```text
ecommerce-backend/
│
├── app/
│   ├── main.py
│   │
│   ├── api/
│   │   ├── responses.py
│   │   └── v1/
│   │       ├── auth.py
│   │       ├── cart.py
│   │       ├── category.py
│   │       ├── orders.py
│   │       ├── products.py
│   │       ├── router.py
│   │       └── users.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── exception_handlers.py
│   │   ├── logging.py
│   │   ├── redis_client.py
│   │   ├── refresh_tokens.py
│   │   └── security.py
│   │
│   ├── database/
│   │   ├── base.py
│   │   ├── database.py
│   │   └── session.py
│   │
│   ├── dependencies/
│   │   ├── auth.py
│   │   ├── permissions.py
│   │   ├── rate_limit.py
│   │   └── redis.py
│   │
│   ├── exceptions/
│   ├── middleware/
│   ├── models/
│   ├── repositories/
│   ├── schemas/
│   ├── services/
│   └── utils/
│
├── migrations/
│   ├── env.py
│   └── versions/
│
├── scripts/
│   └── bootstrap_admin.py
│
├── tests/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── .dockerignore
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── docker-compose.prod.yml
├── Dockerfile
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
├── requirements-prod.txt
└── README.md
```

## Getting Started

### Prerequisites

Install the following:

- Python 3.14
- Docker Desktop
- Git

PostgreSQL and Redis are provided through Docker Compose for local development.

### 1. Clone the Repository

```bash
git clone https://github.com/DaveBhatt/ecommerce-backend.git
cd ecommerce-backend
```

### 2. Create a Virtual Environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

For development, including testing and linting tools:

```powershell
pip install -r requirements-dev.txt
```

### 4. Configure Environment Variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Update `.env` with appropriate local database credentials and a securely generated secret key.

Never commit `.env` or production environment files.

### 5. Start PostgreSQL and Redis

```powershell
docker compose up -d
```

The development Compose configuration provides:

| Service | Host port |
|---|---:|
| PostgreSQL | 5433 |
| Redis | 6379 |

Check service status:

```powershell
docker compose ps
```

### 6. Apply Database Migrations

```powershell
alembic upgrade head
```

### 7. Start the API

```powershell
uvicorn app.main:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

Open Swagger UI:

```text
http://127.0.0.1:8000/docs
```

## Environment Configuration

The application uses environment-based configuration.

Important variables include:

| Variable | Purpose |
|---|---|
| `POSTGRES_DB` | PostgreSQL database name |
| `POSTGRES_USER` | PostgreSQL username |
| `POSTGRES_PASSWORD` | PostgreSQL password |
| `DATABASE_URL` | Application database connection |
| `TEST_DATABASE_URL` | Test database connection |
| `REDIS_URL` | Redis connection URL |
| `SECRET_KEY` | JWT signing secret |
| `ALGORITHM` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh-token lifetime |
| `RATE_LIMIT_LOGIN_REQUESTS` | Login request limit |
| `RATE_LIMIT_LOGIN_WINDOW_SECONDS` | Login rate-limit window |
| `RATE_LIMIT_REGISTER_REQUESTS` | Registration request limit |
| `RATE_LIMIT_REGISTER_WINDOW_SECONDS` | Registration rate-limit window |
| `CORS_ORIGINS` | Allowed frontend origins |
| `APP_ENV` | Application environment |

Refer to `.env.example` for the complete configuration template.

## Testing

The project uses Pytest, HTTPX, and pytest-cov.

Run the full test suite:

```powershell
pytest -v
```

Run tests with coverage:

```powershell
pytest --cov=app --cov-report=term-missing
```

Latest verified local results:

```text
316 passed
95% coverage
```

## Code Quality

Ruff is used for linting and formatting checks.

Run linting:

```powershell
ruff check app tests migrations
```

Check formatting:

```powershell
ruff format --check app tests
```

Format the code:

```powershell
ruff format app tests
```

## Database Migrations

Apply all migrations:

```powershell
alembic upgrade head
```

Check the current migration:

```powershell
alembic current
```

Check whether model changes require a migration:

```powershell
alembic check
```

Generate a new migration:

```powershell
alembic revision --autogenerate -m "describe_schema_change"
```

## Continuous Integration and Deployment

### Continuous Integration (GitHub Actions)

The repository includes a GitHub Actions workflow at:

```text
.github/workflows/ci.yml
```

The workflow runs on pushes and pull requests targeting `main`, as well as manual execution.

It performs:

1. Python environment setup.
2. PostgreSQL and Redis service initialization.
3. Ruff lint checks.
4. Ruff formatting checks.
5. Alembic migration upgrade and downgrade validation.
6. Automated test execution with coverage reporting.
7. Coverage artifact upload.

### Continuous Deployment (Render)

The application is deployed to Render using a Docker-based deployment configuration.

Render is configured to deploy automatically **only after GitHub Actions CI checks pass**.

The deployment process includes:

1. A code change is pushed to the `main` branch.
2. GitHub Actions executes the CI workflow.
3. Render waits for the required CI checks to pass.
4. Render builds the production Docker image and deploys the application.
5. Render uses `/health/ready` as its deployment health-check endpoint.

The readiness endpoint verifies connectivity to both PostgreSQL and Redis before the application is considered ready to receive traffic.

### Production Infrastructure

- **Application hosting:** Render
- **Database:** Neon Serverless PostgreSQL
- **Redis:** Upstash Redis
- **Containerization:** Docker
- **Database migrations:** Alembic

## Docker

The project contains separate Docker configurations for development infrastructure and production-oriented local deployment.

### Development Services

Start PostgreSQL and Redis:

```powershell
docker compose up -d
```

### Production-Oriented Compose Configuration

The production Compose configuration expects:

- A pre-built `ecommerce-backend:local` image.
- A configured `.env.prod` file.
- Existing external PostgreSQL and Redis Docker volumes.

It uses health checks, restart policies, Redis authentication, and persistent external volumes.

Do not use production configuration with development credentials. Keep production secrets outside version control.

## Administrative Bootstrap

The project includes an administrative bootstrap script:

```powershell
python -m scripts.bootstrap_admin
```

It assigns the `ADMIN` role to an existing active user.

The script validates the target database and requires explicit confirmation before making the role assignment.

## Future Improvements

Potential future enhancements include:

### Performance and Scalability

- Redis-based caching for frequently accessed product and category data.
- Cache invalidation strategies to maintain data consistency.
- Database query optimization, indexing, and connection pool tuning.
- Cursor-based pagination and query optimization for large datasets.
- Background task processing for asynchronous operations.

### E-commerce Integrations

- Payment gateway integration (Razorpay, Stripe) with secure payment processing.
- Payment confirmation through verified webhooks.
- Refund processing and payment reconciliation.
- Shipping and logistics provider integration for shipment tracking.
- Email and SMS notifications for order confirmations, payment updates, and delivery status.
- Product image storage using cloud object storage.

### Reliability and Security

- Idempotency keys for payment and order operations.
- Advanced abuse detection and rate-limit monitoring.
- Audit logging for sensitive administrative and financial operations.
- Improved access-token revocation and session management.
- Resilience mechanisms such as retries, timeouts, and circuit breakers for external services.

### Observability and Quality

- Structured application metrics and monitoring dashboards.
- Distributed tracing and centralized log aggregation.
- Load testing and performance benchmarking.
- Expanded integration and end-to-end testing.
- Automated dependency and container security scanning.

## Author

**Dave Bhatt**

Python Backend Developer

GitHub: [DaveBhatt](https://github.com/DaveBhatt)
