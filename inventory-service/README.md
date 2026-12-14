# Inventory service

FastAPI satellite service. It owns the `inventory` PostgreSQL schema and only reads existing Prisma tables in `public`.

## Local setup

1. From this directory, create and activate a virtualenv and install dependencies:

   ```bash
   cd inventory-service
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

2. Set `DATABASE_URL` to the same Neon database used by the Node backend. Use the direct Neon connection for Alembic migrations if the pooled URL does not permit DDL. The service accepts `postgresql://...` or `postgresql+psycopg://...` URLs.
3. Set `JWT_SECRET` to exactly the value configured in `restobar-backend`; never use the backend's development fallback in deployment. Set `CORS_ORIGINS` to comma-separated origins, for example `http://localhost:5173,https://your-app.vercel.app`. Vercel preview origins ending in `.vercel.app` are also accepted.
4. Apply the isolated schema migration and start the API:

   ```bash
   alembic upgrade head
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

API docs are at `http://localhost:8000/docs`; liveness/database check is `http://localhost:8000/health`.

## Database permissions

The simplest setup uses the same Neon database role as Prisma. For a dedicated role, grant it read access to the existing tables and write access to `inventory`; migration execution also needs permission to create that schema and reference `public."Product"`:

```sql
GRANT CONNECT ON DATABASE your_database TO inventory_service;
GRANT USAGE ON SCHEMA public TO inventory_service;
GRANT SELECT ON TABLE public."Product", public."Category", public."Order", public."OrderItem",
  public."Payment", public."CashSale", public."CashSaleOrder" TO inventory_service;
CREATE SCHEMA IF NOT EXISTS inventory AUTHORIZATION inventory_service;
GRANT USAGE, CREATE ON SCHEMA inventory TO inventory_service;
```

Run the migration as a role authorized to create the `inventory` schema and add a foreign key referencing `public."Product"`. If migrations and runtime use separate roles, grant the runtime role `USAGE` on `inventory`, DML on both inventory tables, and usage/select on their identity sequences after migration. Keep Prisma migrations pointed at `public`; Alembic's version table and new tables stay in `inventory`.

## Routes

- `GET /api/inventory/items`, `POST /api/inventory/items`, `PATCH /api/inventory/items/{id}`, `DELETE /api/inventory/items/{id}`
- `POST /api/inventory/items/{id}/movements`, `GET /api/inventory/items/{id}/movements`
- `GET /api/inventory/alerts`
- `GET /api/reports/sales?from=YYYY-MM-DD&to=YYYY-MM-DD`
- `GET /api/reports/sales.csv?from=YYYY-MM-DD&to=YYYY-MM-DD`

All `/api` routes require the shared Node JWT. Admin owns inventory writes; Admin and Cashier can read stock alerts, inventory and reports.
