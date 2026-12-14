from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class InventoryItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(default="unidad", min_length=1, max_length=32)
    quantity: Decimal = Field(default=Decimal("0"), ge=0)
    low_stock_threshold: Decimal = Field(default=Decimal("0"), ge=0)
    product_id: str | None = None


class InventoryItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    low_stock_threshold: Decimal | None = Field(default=None, ge=0)
    product_id: str | None = None
    is_active: bool | None = None


class MovementCreate(BaseModel):
    movement_type: Literal["ENTRY", "WASTE", "ADJUSTMENT"]
    quantity: Decimal = Field(gt=0)
    reason: str | None = Field(default=None, max_length=250)


class InventoryItemOut(BaseModel):
    id: int
    name: str
    unit: str
    quantity: Decimal
    low_stock_threshold: Decimal
    product_id: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class MovementOut(BaseModel):
    id: int
    inventory_item_id: int
    movement_type: str
    quantity: Decimal
    reason: str | None
    created_by: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
