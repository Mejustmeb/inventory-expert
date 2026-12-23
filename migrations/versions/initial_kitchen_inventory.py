"""create kitchen inventory tables

Revision ID: kitchen_demo_001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "kitchen_demo_001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table("kitchens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_kitchens_user_id", "kitchens", ["user_id"])

    op.create_table("zones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kitchen_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("cols", sa.Integer(), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("layout_json", sa.Text(), nullable=False),
        sa.Column("before_photo_path", sa.String(length=255), nullable=True),
        sa.Column("final_photo_path", sa.String(length=255), nullable=True),
        sa.Column("layout_alpha_json", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["kitchen_id"], ["kitchens.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_zones_kitchen_id", "zones", ["kitchen_id"])

    op.create_table("kitchen_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("item_format", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("fill_level", sa.String(length=10), nullable=True),
        sa.Column("reorder", sa.Boolean(), nullable=False),
        sa.Column("slot_code", sa.String(length=32), nullable=True),
        sa.Column("placement_type", sa.String(length=40), nullable=True),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_kitchen_items_zone_id", "kitchen_items", ["zone_id"])


def downgrade():
    op.drop_index("ix_kitchen_items_zone_id", table_name="kitchen_items")
    op.drop_table("kitchen_items")
    op.drop_index("ix_zones_kitchen_id", table_name="zones")
    op.drop_table("zones")
    op.drop_index("ix_kitchens_user_id", table_name="kitchens")
    op.drop_table("kitchens")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
