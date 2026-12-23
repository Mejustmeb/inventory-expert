import io
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, render_template, request, send_file, send_from_directory, session
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.utils import secure_filename

from .extensions import db
from .models import Kitchen, KitchenItem, User, Zone

api_bp = Blueprint("api", __name__, url_prefix="/api")
ui_bp = Blueprint("ui", __name__)


class DemoLimitError(Exception):
    pass


def current_user():
    user_id = session.get("user_id")
    return db.session.get(User, user_id) if user_id else None


def login_required_json():
    user = current_user()
    if user is None:
        return None, (jsonify({"error": "Login required"}), 401)
    return user, None


def owned_kitchen(user):
    kitchen = Kitchen.query.filter_by(user_id=user.id).first()
    if kitchen is None:
        return None, (jsonify({"error": "Create a kitchen first"}), 404)
    return kitchen, None


def owned_zone(kitchen, zone_id):
    zone = db.session.get(Zone, zone_id)
    if zone is None or zone.kitchen_id != kitchen.id:
        return None, (jsonify({"error": "Zone not found"}), 404)
    return zone, None


def photo_dir():
    path = Path(current_app.instance_path) / "area_photos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reorder_for(fill_level):
    return fill_level in {"1/4", "low"}


def placement_suggestion(name):
    lower = name.lower()
    if any(word in lower for word in ("salt", "pepper", "spice", "season", "oregano", "paprika", "cinnamon", "garlic powder")):
        return "Spices & seasonings together"
    if any(word in lower for word in ("can", "beans", "tomato", "soup", "tuna", "corn")):
        return "Canned goods grouped by aisle category"
    if any(word in lower for word in ("oil", "flour", "sugar", "baking", "bake", "yeast")):
        return "Baking supplies and oils grouped separately"
    return "Store in matching shelf/drawer category"


@ui_bp.get("/")
def index():
    return render_template("index.html")


@api_bp.post("/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if "@" not in email or len(password) < 6:
        return jsonify({"error": "Use an email and a password of at least 6 characters"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Account already exists"}), 409
    user = User(email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    session["user_id"] = user.id
    return jsonify({"id": user.id, "email": user.email}), 201


@api_bp.post("/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = User.query.filter_by(email=email).first()
    if user is None or not user.check_password(password):
        return jsonify({"error": "Invalid email or password"}), 401
    session["user_id"] = user.id
    return jsonify({"id": user.id, "email": user.email}), 200


@api_bp.post("/auth/logout")
def logout():
    session.pop("user_id", None)
    return jsonify({"logged_out": True}), 200


@api_bp.get("/auth/me")
def me():
    user, error = login_required_json()
    if error:
        return error
    kitchen = Kitchen.query.filter_by(user_id=user.id).first()
    return jsonify({"id": user.id, "email": user.email, "kitchen_id": kitchen.id if kitchen else None}), 200


@api_bp.get("/kitchen")
@api_bp.post("/kitchen")
def kitchen():
    user, error = login_required_json()
    if error:
        return error
    if request.method == "GET":
        kitchen = Kitchen.query.filter_by(user_id=user.id).first()
        return jsonify({"kitchen": {"id": kitchen.id, "name": kitchen.name} if kitchen else None}), 200

    existing = Kitchen.query.filter_by(user_id=user.id).first()
    if existing:
        return jsonify({"error": "Demo limit: one kitchen per account", "upgrade_note": "Future addons may support multiple rooms or kitchens."}), 409
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "My Kitchen").strip() or "My Kitchen"
    kitchen = Kitchen(user_id=user.id, name=name)
    db.session.add(kitchen)
    db.session.commit()
    return jsonify({"id": kitchen.id, "name": kitchen.name}), 201


@api_bp.get("/zones")
def list_zones():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    return jsonify([{
        "id": zone.id,
        "name": zone.name,
        "kind": zone.kind,
        "cols": zone.cols,
        "rows": zone.rows,
        "layout": json.loads(zone.layout_json),
        "before_photo_url": f"/api/zones/{zone.id}/photo/before" if zone.before_photo_path else None,
        "final_photo_url": f"/api/zones/{zone.id}/photo/final" if zone.final_photo_path else None,
        "layout_alpha": json.loads(zone.layout_alpha_json) if zone.layout_alpha_json else None,
    } for zone in kitchen.zones]), 200


@api_bp.post("/zones")
def create_zone():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    if len(kitchen.zones) >= 1:
        return jsonify({"error": "Demo limit: one zone per kitchen", "upgrade_note": "Future multi-zone support can add another drawer, pantry, or counter."}), 409
    data = request.get_json(silent=True) or {}
    kind = (data.get("kind") or "pantry").lower()
    if kind not in {"drawer", "pantry", "counter"}:
        return jsonify({"error": "Zone kind must be drawer, pantry, or counter"}), 400
    name = (data.get("name") or kind.title()).strip()
    zone = Zone(kitchen_id=kitchen.id, name=name, kind=kind)
    db.session.add(zone)
    db.session.commit()
    return jsonify({"id": zone.id, "name": zone.name, "kind": zone.kind, "limit_note": "This demo allows 1 kitchen and 1 drawer/pantry/counter zone."}), 201


@api_bp.get("/zones/<int:zone_id>")
def get_zone(zone_id):
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    return jsonify({
        "id": zone.id,
        "name": zone.name,
        "kind": zone.kind,
        "cols": zone.cols,
        "rows": zone.rows,
        "layout": json.loads(zone.layout_json),
        "before_photo_url": f"/api/zones/{zone.id}/photo/before" if zone.before_photo_path else None,
        "final_photo_url": f"/api/zones/{zone.id}/photo/final" if zone.final_photo_path else None,
        "layout_alpha": json.loads(zone.layout_alpha_json) if zone.layout_alpha_json else None,
    }), 200


@api_bp.post("/zones/<int:zone_id>/photo")
def upload_zone_photo(zone_id):
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    kind = (request.form.get("kind") or "before").lower()
    if kind not in {"before", "final"}:
        return jsonify({"error": "kind must be before or final"}), 400
    upload = request.files.get("photo")
    if upload is None or not upload.filename:
        return jsonify({"error": "Photo file required"}), 400
    try:
        image = Image.open(upload.stream)
        image.verify()
        upload.stream.seek(0)
        with Image.open(upload.stream) as source:
            source = ImageOps.exif_transpose(source).convert("RGB")
            source.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            source.save(output, format="JPEG", quality=82, optimize=True)
    except (UnidentifiedImageError, OSError, ValueError):
        return jsonify({"error": "Invalid image file"}), 400

    filename = f"{uuid.uuid4().hex}-{secure_filename(upload.filename or 'zone')[:40]}.jpg"
    target = photo_dir() / filename
    target.write_bytes(output.getvalue())
    previous = zone.before_photo_path if kind == "before" else zone.final_photo_path
    if kind == "before":
        zone.before_photo_path = f"area_photos/{filename}"
    else:
        zone.final_photo_path = f"area_photos/{filename}"
    db.session.commit()
    if previous:
        old = (Path(current_app.instance_path) / previous).resolve()
        root = (Path(current_app.instance_path) / "area_photos").resolve()
        try:
            old.relative_to(root)
            if old.is_file():
                old.unlink()
        except (OSError, ValueError):
            pass
    url = f"/api/zones/{zone.id}/photo/{kind}"
    return jsonify({"url": url, "filename": filename}), 201


@api_bp.get("/zones/<int:zone_id>/photo/<kind>")
def serve_zone_photo(zone_id, kind):
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    stored = zone.before_photo_path if kind == "before" else zone.final_photo_path
    if not stored:
        return jsonify({"error": "Photo not found"}), 404
    root = Path(current_app.instance_path)
    path = (root / stored).resolve()
    photo_root = (root / "area_photos").resolve()
    try:
        path.relative_to(photo_root)
    except ValueError:
        return jsonify({"error": "Invalid photo path"}), 404
    return send_from_directory(photo_root, path.name, mimetype="image/jpeg")


@api_bp.put("/layout/alpha")
def save_layout_alpha():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    zone_id = data.get("zone_id")
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    layout = data.get("layout")
    if not isinstance(layout, list):
        return jsonify({"error": "layout must be a list of shelf/drawer boxes"}), 400
    zone.layout_json = json.dumps(layout)
    zone.layout_alpha_json = json.dumps({
        "kind": "layout-alpha",
        "boxes": layout,
        "final_photo_path": zone.final_photo_path,
        "captured_at": data.get("captured_at"),
    })
    db.session.commit()
    return jsonify({"layout_alpha": json.loads(zone.layout_alpha_json), "reload_safe": True}), 200


@api_bp.get("/layout/alpha")
def get_layout_alpha():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    zone_id = request.args.get("zone_id", type=int)
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    return jsonify({
        "final_photo_url": f"/api/zones/{zone.id}/photo/final" if zone.final_photo_path else None,
        "layout_alpha": json.loads(zone.layout_alpha_json) if zone.layout_alpha_json else None,
        "boxes": json.loads(zone.layout_json),
    }), 200


@api_bp.post("/layout/draft")
def layout_draft():
    user, error = login_required_json()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    zone_id = data.get("zone_id")
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    boxes = zone.layout_json and json.loads(zone.layout_json)
    if boxes:
        return jsonify({"boxes": boxes, "source": "saved-layout"}), 200
    kind = zone.kind
    cols = zone.cols
    rows = 4 if kind == "counter" else 6
    boxes = []
    for row in range(rows):
        boxes.append({"id": f"{kind}-r{row + 1}", "kind": "S" if kind != "drawer" else "D", "col_start": 1, "col_end": cols, "row_start": row + 1, "row_end": row + 1})
    return jsonify({"boxes": boxes, "source": "lightweight-auto-grid"}), 200


@api_bp.get("/items")
@api_bp.post("/items")
def kitchen_items():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error

    if request.method == "GET":
        zone_id = request.args.get("zone_id", type=int)
        query = KitchenItem.query.join(Zone).join(Kitchen).filter(Kitchen.user_id == user.id)
        if zone_id:
            query = query.filter(KitchenItem.zone_id == zone_id)
        items = query.order_by(KitchenItem.order_index, KitchenItem.id).all()
        reorder = [item.to_dict() for item in items if item.reorder]
        return jsonify({"items": [item.to_dict() for item in items], "reorder": reorder}), 200

    data = request.get_json(silent=True) or {}
    zone_id = data.get("zone_id")
    zone, error = owned_zone(kitchen, zone_id)
    if error:
        return error
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Item name is required"}), 400
    item_format = data.get("format") or "count"
    if item_format not in {"count", "fill"}:
        return jsonify({"error": "format must be count or fill"}), 400
    quantity = None
    fill_level = None
    if item_format == "count":
        quantity = data.get("quantity")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 0:
            return jsonify({"error": "count quantity must be a non-negative integer"}), 400
    else:
        fill_level = data.get("fill_level")
        if fill_level not in {"F", "3/4", "1/2", "1/4", "low"}:
            return jsonify({"error": "fill_level must be F, 3/4, 1/2, 1/4, or low"}), 400

    suggested = placement_suggestion(name)
    slot_code = data.get("slot_code") or (f"{zone.name.upper()}-S1" if zone.kind != "drawer" else f"{zone.name.upper()}-D1")
    item = KitchenItem(
        zone_id=zone.id,
        name=name,
        item_format=item_format,
        quantity=quantity,
        fill_level=fill_level,
        reorder=reorder_for(fill_level),
        slot_code=slot_code,
        placement_type=suggested,
        order_index=KitchenItem.query.filter_by(zone_id=zone.id).count(),
    )
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@api_bp.patch("/items/<int:item_id>")
def patch_item(item_id):
    user, error = login_required_json()
    if error:
        return error
    item = db.session.get(KitchenItem, item_id)
    if item is None or item.zone.kitchen.user_id != user.id:
        return jsonify({"error": "Item not found"}), 404
    data = request.get_json(silent=True) or {}
    if "quantity" in data:
        delta = data.get("delta")
        if delta is not None:
            if not isinstance(delta, int) or isinstance(delta, bool):
                return jsonify({"error": "delta must be an integer"}), 400
            quantity = (item.quantity or 0) + delta
        else:
            quantity = data["quantity"]
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 0:
            return jsonify({"error": "quantity cannot go below zero"}), 400
        item.quantity = quantity
    if "fill_level" in data:
        item.fill_level = data["fill_level"]
        item.reorder = reorder_for(item.fill_level)
    if "slot_code" in data:
        item.slot_code = data["slot_code"]
    db.session.commit()
    return jsonify(item.to_dict()), 200


@api_bp.delete("/items/<int:item_id>")
def delete_item(item_id):
    user, error = login_required_json()
    if error:
        return error
    item = db.session.get(KitchenItem, item_id)
    if item is None or item.zone.kitchen.user_id != user.id:
        return jsonify({"error": "Item not found"}), 404
    db.session.delete(item)
    db.session.commit()
    return jsonify({"deleted": item_id}), 200


@api_bp.get("/export")
def export_items():
    user, error = login_required_json()
    if error:
        return error
    kitchen, error = owned_kitchen(user)
    if error:
        return error
    items = KitchenItem.query.join(Zone).filter(Zone.kitchen_id == kitchen.id).order_by(KitchenItem.order_index, KitchenItem.id).all()
    records = [{**item.to_dict(), "zone": item.zone.name, "status": "Reorder" if item.reorder else "OK"} for item in items]
    export_format = (request.args.get("format") or "json").lower()
    if export_format == "csv":
        import csv
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=["id", "name", "format", "quantity", "fill_level", "reorder", "slot_code", "placement_type", "order_index", "zone", "status"])
        writer.writeheader()
        writer.writerows(records)
        return Response(output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=kitchen-inventory.csv"})
    return jsonify({"items": records, "kitchen": kitchen.name, "future_addons": ["Vision item auto-add", "Arrangement ideas", "Learned label recognition"]})


@api_bp.post("/backup")
def backup():
    user, error = login_required_json()
    if error:
        return error
    database = db.engine.url.database
    if not database or database == ":memory:":
        return jsonify({"error": "File-backed SQLite required"}), 400
    source_path = Path(database)
    if not source_path.is_absolute():
        source_path = Path(current_app.instance_path) / source_path
    with tempfile.TemporaryDirectory(prefix="kitchen-inventory-backup-") as temp:
        snapshot = Path(temp) / "kitchen.sqlite3"
        source = sqlite3.connect(source_path)
        destination = sqlite3.connect(snapshot)
        source.backup(destination)
        destination.close()
        source.close()
        integrity_connection = sqlite3.connect(snapshot)
        integrity = integrity_connection.execute("PRAGMA integrity_check").fetchone()[0]
        integrity_connection.close()
        if integrity != "ok":
            return jsonify({"error": "Backup database failed integrity_check"}), 500

        photos = set()
        for zone in Zone.query.join(Kitchen).filter(Kitchen.user_id == user.id).all():
            for stored in (zone.before_photo_path, zone.final_photo_path):
                if stored:
                    photos.add(Path(stored).name)

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot, "database.sqlite3")
            archive.writestr("manifest.json", json.dumps({
                "timestamp": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                "migration": "kitchen_demo_001",
                "items": KitchenItem.query.join(Zone).join(Kitchen).filter(Kitchen.user_id == user.id).count(),
                "layouts": Zone.query.join(Kitchen).filter(Kitchen.user_id == user.id).count(),
                "photos": sorted(photos),
            }))
            photo_root = Path(current_app.instance_path) / "area_photos"
            for filename in sorted(photos):
                photo_path = photo_root / filename
                if photo_path.is_file():
                    archive.write(photo_path, f"area_photos/{filename}")
        zip_buffer.seek(0)
        return send_file(zip_buffer, mimetype="application/zip", as_attachment=True, download_name="kitchen-inventory-backup.zip")


@api_bp.post("/restore")
def restore():
    user, error = login_required_json()
    if error:
        return error
    upload = request.files.get("backup")
    if upload is None or not upload.filename:
        return jsonify({"error": "Backup zip is required"}), 400

    database = db.engine.url.database
    if not database or database == ":memory:":
        return jsonify({"error": "File-backed SQLite required"}), 400
    live_db = Path(database)
    if not live_db.is_absolute():
        live_db = Path(current_app.instance_path) / live_db

    with tempfile.TemporaryDirectory(prefix="kitchen-inventory-restore-") as temp:
        stage = Path(temp)
        archive_path = stage / "backup.zip"
        upload.save(archive_path)
        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                names = []
                for member in archive.infolist():
                    name = member.filename
                    if not name or "\\" in name or name.startswith("/") or ".." in Path(name).parts:
                        raise ValueError("Path traversal is not allowed")
                    if name in names:
                        raise ValueError("Duplicate archive member")
                    names.append(name)
                if "database.sqlite3" not in names or "manifest.json" not in names:
                    raise ValueError("Manifest or database snapshot missing")
                manifest = json.loads(archive.read("manifest.json"))
                if manifest.get("migration") != "kitchen_demo_001":
                    raise ValueError("Unsupported migration baseline")
                archive.extract("database.sqlite3", stage)
                photo_files = manifest.get("photos", [])
                if not isinstance(photo_files, list):
                    raise ValueError("Invalid photo manifest")
                staged_photos = stage / "area_photos"
                staged_photos.mkdir()
                for filename in photo_files:
                    if not isinstance(filename, str) or filename != secure_filename(filename) or not filename.lower().endswith(".jpg"):
                        raise ValueError("Invalid photo filename")
                    archive.extract(f"area_photos/{filename}", stage)
                    source = stage / "area_photos" / filename
                    if not source.is_file():
                        raise ValueError("Referenced photo missing")
                    try:
                        with Image.open(source) as image:
                            if image.format != "JPEG":
                                raise ValueError("Photo is not JPEG")
                            image.verify()
                    except (UnidentifiedImageError, OSError, ValueError):
                        raise ValueError("Invalid photo in backup")
        except (zipfile.BadZipFile, json.JSONDecodeError, KeyError, OSError, ValueError) as error:
            return jsonify({"error": f"Invalid backup: {error}"}), 400

        staged_db = stage / "database.sqlite3"
        integrity_connection = sqlite3.connect(staged_db)
        integrity = integrity_connection.execute("PRAGMA integrity_check").fetchone()[0]
        integrity_connection.close()
        if integrity != "ok":
            return jsonify({"error": "Backup database failed integrity_check"}), 400

        staged_connection = sqlite3.connect(staged_db)
        restored_items = staged_connection.execute("SELECT COUNT(*) FROM kitchen_items").fetchone()[0]
        restored_layouts = staged_connection.execute("SELECT COUNT(*) FROM zones").fetchone()[0]
        staged_connection.close()

        rollback = stage / f"rollback-{uuid.uuid4().hex}.sqlite3"
        db.session.remove()
        db.engine.dispose(close=True)
        shutil.copy2(live_db, rollback)
        shutil.copy2(staged_db, live_db)

        photo_root = Path(current_app.instance_path) / "area_photos"
        photo_root.mkdir(parents=True, exist_ok=True)
        staged_photo_root = stage / "area_photos"
        for existing in photo_root.glob("*.jpg"):
            existing.unlink(missing_ok=True)
        for photo in staged_photo_root.glob("*.jpg"):
            shutil.copy2(photo, photo_root / photo.name)

        return jsonify({"restored_items": restored_items, "restored_layouts": restored_layouts, "restored_photos": len(list(staged_photo_root.glob("*.jpg"))) }), 200
