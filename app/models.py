from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    kitchens = db.relationship("Kitchen", back_populates="owner", cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Kitchen(db.Model):
    __tablename__ = "kitchens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False, default="My Kitchen")

    owner = db.relationship("User", back_populates="kitchens")
    zones = db.relationship("Zone", back_populates="kitchen", cascade="all, delete-orphan")


class Zone(db.Model):
    __tablename__ = "zones"

    id = db.Column(db.Integer, primary_key=True)
    kitchen_id = db.Column(db.Integer, db.ForeignKey("kitchens.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False, default="My Zone")
    kind = db.Column(db.String(20), nullable=False, default="pantry")
    cols = db.Column(db.Integer, nullable=False, default=4)
    rows = db.Column(db.Integer, nullable=False, default=20)
    layout_json = db.Column(db.Text, nullable=False, default="[]")
    before_photo_path = db.Column(db.String(255), nullable=True)
    final_photo_path = db.Column(db.String(255), nullable=True)
    layout_alpha_json = db.Column(db.Text, nullable=True)

    kitchen = db.relationship("Kitchen", back_populates="zones")
    items = db.relationship("KitchenItem", back_populates="zone", cascade="all, delete-orphan")


class KitchenItem(db.Model):
    __tablename__ = "kitchen_items"

    id = db.Column(db.Integer, primary_key=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    item_format = db.Column(db.String(20), nullable=False, default="count")
    quantity = db.Column(db.Integer, nullable=True)
    fill_level = db.Column(db.String(10), nullable=True)
    reorder = db.Column(db.Boolean, nullable=False, default=False)
    slot_code = db.Column(db.String(32), nullable=True)
    placement_type = db.Column(db.String(40), nullable=True)
    order_index = db.Column(db.Integer, nullable=False, default=0)

    zone = db.relationship("Zone", back_populates="items")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "format": self.item_format,
            "quantity": self.quantity,
            "fill_level": self.fill_level,
            "reorder": self.reorder,
            "slot_code": self.slot_code,
            "placement_type": self.placement_type,
            "order_index": self.order_index,
        }
