"""Create isolated inventory tables.

Revision ID: 0001_inventory_tables
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_inventory_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS inventory")
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False, server_default="unidad"),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False, server_default="0"),
        sa.Column("low_stock_threshold", sa.Numeric(12, 3), nullable=False, server_default="0"),
        sa.Column("product_id", sa.Text(), nullable=True, unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity >= 0", name="ck_inventory_items_quantity_nonnegative"),
        sa.CheckConstraint("low_stock_threshold >= 0", name="ck_inventory_items_threshold_nonnegative"),
        schema="inventory",
    )
    op.execute('ALTER TABLE inventory.inventory_items ADD CONSTRAINT fk_inventory_items_product FOREIGN KEY (product_id) REFERENCES public."Product" (id) ON DELETE SET NULL')
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("inventory_item_id", sa.BigInteger(), nullable=False),
        sa.Column("movement_type", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
        sa.Column("reason", sa.String(250), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("movement_type IN ('ENTRY', 'WASTE', 'ADJUSTMENT')", name="ck_stock_movements_type"),
        sa.CheckConstraint("quantity > 0", name="ck_stock_movements_quantity_positive"),
        sa.ForeignKeyConstraint(["inventory_item_id"], ["inventory.inventory_items.id"], ondelete="RESTRICT"),
        schema="inventory",
    )
    op.create_index("ix_stock_movements_item_created", "stock_movements", ["inventory_item_id", "created_at"], schema="inventory")
    op.execute("GRANT USAGE ON SCHEMA inventory TO CURRENT_USER")


def downgrade():
    op.drop_table("stock_movements", schema="inventory")
    op.drop_table("inventory_items", schema="inventory")
