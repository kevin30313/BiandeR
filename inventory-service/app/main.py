from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import csv
import io

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import allow_roles
from app.config import settings
from app.database import SessionLocal
from app.schemas import InventoryItemCreate, InventoryItemOut, InventoryItemUpdate, MovementCreate, MovementOut


@asynccontextmanager
async def lifespan(_app: FastAPI):
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    yield


app = FastAPI(title="Restobar Inventory and Sales Reports", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://[a-zA-Z0-9-]+\.vercel\.app",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def get_db():
    with SessionLocal() as db:
        yield db


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/inventory/items", response_model=list[InventoryItemOut])
def list_items(_user=Depends(allow_roles("ADMIN", "CASHIER")), db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("SELECT * FROM inventory.inventory_items WHERE is_active = true ORDER BY name")).mappings().all()]


@app.post("/api/inventory/items", response_model=InventoryItemOut, status_code=201)
def create_item(body: InventoryItemCreate, user=Depends(allow_roles("ADMIN")), db: Session = Depends(get_db)):
    try:
        result = db.execute(text("""
            INSERT INTO inventory.inventory_items (name, unit, quantity, low_stock_threshold, product_id)
            VALUES (:name, :unit, :quantity, :threshold, :product_id) RETURNING *
        """), {"name": body.name, "unit": body.unit, "quantity": body.quantity,
              "threshold": body.low_stock_threshold, "product_id": body.product_id}).mappings().one()
        if body.quantity > 0:
            db.execute(text("""
                INSERT INTO inventory.stock_movements (inventory_item_id, movement_type, quantity, reason, created_by)
                VALUES (:id, 'ENTRY', :quantity, 'Stock inicial', :user_id)
            """), {"id": result["id"], "quantity": body.quantity, "user_id": user["userId"]})
        db.commit()
        return dict(result)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="El product_id no existe o ya está vinculado a inventario") from exc


@app.patch("/api/inventory/items/{item_id}", response_model=InventoryItemOut)
def update_item(item_id: int, body: InventoryItemUpdate, _user=Depends(allow_roles("ADMIN")), db: Session = Depends(get_db)):
    values = body.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="No se enviaron campos para actualizar")
    columns = {"name", "unit", "low_stock_threshold", "product_id", "is_active"}
    if set(values) - columns:
        raise HTTPException(status_code=400, detail="Campo no permitido")
    if values.get("is_active") is False:
        values["product_id"] = None
    assignments = ", ".join(f"{key} = :{key}" for key in values)
    values["id"] = item_id
    try:
        row = db.execute(text(f"UPDATE inventory.inventory_items SET {assignments}, updated_at = now() WHERE id = :id RETURNING *"), values).mappings().first()
        if row is None:
            raise HTTPException(status_code=404, detail="Ítem de inventario no encontrado")
        db.commit()
        return dict(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ese producto ya está vinculado a otro ítem activo") from exc


@app.delete("/api/inventory/items/{item_id}", status_code=204)
def deactivate_item(item_id: int, _user=Depends(allow_roles("ADMIN")), db: Session = Depends(get_db)):
    row = db.execute(text("UPDATE inventory.inventory_items SET is_active = false, product_id = NULL, updated_at = now() WHERE id = :id RETURNING id"), {"id": item_id}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Ítem de inventario no encontrado")
    db.commit()
    return Response(status_code=204)


@app.post("/api/inventory/items/{item_id}/movements", response_model=MovementOut, status_code=201)
def create_movement(item_id: int, body: MovementCreate, user=Depends(allow_roles("ADMIN")), db: Session = Depends(get_db)):
    item = db.execute(text("SELECT * FROM inventory.inventory_items WHERE id = :id AND is_active = true FOR UPDATE"), {"id": item_id}).mappings().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Ítem de inventario no encontrado")
    delta = body.quantity if body.movement_type in ("ENTRY", "ADJUSTMENT") else -body.quantity
    quantity = item["quantity"] + delta
    if quantity < 0:
        raise HTTPException(status_code=409, detail="La merma supera el stock disponible")
    db.execute(text("UPDATE inventory.inventory_items SET quantity = :quantity, updated_at = now() WHERE id = :id"), {"quantity": quantity, "id": item_id})
    movement = db.execute(text("""
        INSERT INTO inventory.stock_movements (inventory_item_id, movement_type, quantity, reason, created_by)
        VALUES (:item_id, :movement_type, :quantity, :reason, :user_id) RETURNING *
    """), {"item_id": item_id, "movement_type": body.movement_type, "quantity": body.quantity,
          "reason": body.reason, "user_id": user["userId"]}).mappings().one()
    db.commit()
    return movement


@app.get("/api/inventory/items/{item_id}/movements", response_model=list[MovementOut])
def list_movements(item_id: int, _user=Depends(allow_roles("ADMIN", "CASHIER")), db: Session = Depends(get_db)):
    exists = db.execute(text("SELECT 1 FROM inventory.inventory_items WHERE id = :id"), {"id": item_id}).first()
    if not exists:
        raise HTTPException(status_code=404, detail="Ítem de inventario no encontrado")
    return [dict(row) for row in db.execute(text("SELECT * FROM inventory.stock_movements WHERE inventory_item_id = :id ORDER BY created_at DESC"), {"id": item_id}).mappings().all()]


@app.get("/api/inventory/alerts", response_model=list[InventoryItemOut])
def inventory_alerts(_user=Depends(allow_roles("ADMIN", "CASHIER")), db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("""
        SELECT * FROM inventory.inventory_items
        WHERE quantity <= low_stock_threshold OR quantity = 0
        ORDER BY quantity ASC, name ASC
    """)).mappings().all()]


def as_decimal(value) -> Decimal:
    """Normalize PostgreSQL numeric, float and integer values for exact accumulation."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def sales_report(db: Session, start: date, end: date) -> dict:
    if end < start:
        raise HTTPException(status_code=400, detail="La fecha 'to' debe ser igual o posterior a 'from'")
    start_at = datetime.combine(start, time.min)
    end_exclusive = datetime.combine(end + timedelta(days=1), time.min)
    # Ambos formatos consumen este mismo resultado y estas mismas fronteras [from, to + 1 día).
    charges = db.execute(text("""
        WITH charges AS (
          SELECT cs.id::text AS charge_id, cs."createdAt" AS charged_at, cs."totalAmount" AS amount,
                 COALESCE(cs."paymentMethod"::text, 'UNASSIGNED') AS payment_method, 'CASH_SALE' AS source
          FROM public."CashSale" cs
          WHERE cs."createdAt" >= :start_at AND cs."createdAt" < :end_exclusive
          UNION ALL
          SELECT p.id::text, p."createdAt", p.amount, p."paymentMethod"::text, 'PAYMENT'
          FROM public."Payment" p
          WHERE p."createdAt" >= :start_at AND p."createdAt" < :end_exclusive
            AND NOT EXISTS (SELECT 1 FROM public."CashSaleOrder" cso WHERE cso."orderId" = p."orderId")
        )
        SELECT charge_id, charged_at, amount, payment_method, source FROM charges ORDER BY charged_at DESC
    """), {"start_at": start_at, "end_exclusive": end_exclusive}).mappings().all()
    # Asignar ítems al momento del cobro correspondiente. CashSaleOrder evita inferir cobros desde órdenes no pagadas.
    products = db.execute(text("""
        WITH charged_orders AS (
          SELECT cso."orderId" AS order_id, cs."createdAt" AS charged_at
          FROM public."CashSaleOrder" cso JOIN public."CashSale" cs ON cs.id = cso."cashSaleId"
          WHERE cs."createdAt" >= :start_at AND cs."createdAt" < :end_exclusive
          UNION ALL
          SELECT p."orderId", p."createdAt" FROM public."Payment" p
          WHERE p."createdAt" >= :start_at AND p."createdAt" < :end_exclusive
            AND NOT EXISTS (SELECT 1 FROM public."CashSaleOrder" cso WHERE cso."orderId" = p."orderId")
        )
        SELECT oi."productId" AS product_id, pr.name, SUM(oi.quantity)::integer AS quantity,
               SUM(oi.quantity * oi."unitPrice")::numeric AS total_amount
        FROM charged_orders co
        JOIN public."OrderItem" oi ON oi."orderId" = co.order_id
        JOIN public."Product" pr ON pr.id = oi."productId"
        GROUP BY oi."productId", pr.name ORDER BY SUM(oi.quantity) DESC, pr.name
    """), {"start_at": start_at, "end_exclusive": end_exclusive}).mappings().all()
    by_method: dict[str, dict] = {}
    normalized_charges = []
    for charge in charges:
        normalized_charge = {**dict(charge), "amount": as_decimal(charge["amount"])}
        normalized_charges.append(normalized_charge)
        bucket = by_method.setdefault(charge["payment_method"], {"count": 0, "total": Decimal("0")})
        bucket["count"] += 1
        bucket["total"] += normalized_charge["amount"]
    normalized_products = [
        {**dict(product), "total_amount": as_decimal(product["total_amount"])}
        for product in products
    ]
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "salesCount": len(normalized_charges),
        "totalAmount": sum((c["amount"] for c in normalized_charges), Decimal("0")),
        "byMethod": by_method,
        "charges": normalized_charges,
        "topProducts": normalized_products,
    }


@app.get("/api/reports/sales")
def get_sales_report(from_date: date = Query(alias="from"), to_date: date = Query(alias="to"),
                     _user=Depends(allow_roles("ADMIN", "CASHIER")), db: Session = Depends(get_db)):
    return sales_report(db, from_date, to_date)


@app.get("/api/reports/sales.csv")
def get_sales_csv(from_date: date = Query(alias="from"), to_date: date = Query(alias="to"),
                  _user=Depends(allow_roles("ADMIN", "CASHIER")), db: Session = Depends(get_db)):
    report = sales_report(db, from_date, to_date)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["tipo", "id_cobro", "fecha", "monto", "metodo_pago"])
    for charge in report["charges"]:
        writer.writerow([charge["source"], charge["charge_id"], charge["charged_at"].isoformat(), charge["amount"], charge["payment_method"]])
    writer.writerow([])
    writer.writerow(["producto_id", "producto", "cantidad", "total"])
    for product in report["topProducts"]:
        writer.writerow([product["product_id"], product["name"], product["quantity"], product["total_amount"]])
    return Response(output.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=ventas-{from_date}-a-{to_date}.csv"})
