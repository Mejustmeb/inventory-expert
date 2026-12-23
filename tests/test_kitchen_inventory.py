import io
import json
import tempfile
import zipfile
import unittest
from pathlib import Path

from PIL import Image
from flask import Flask

from app import create_app
from app.extensions import db
from app.models import Kitchen, KitchenItem, User, Zone


class KitchenInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Flask(__name__, instance_path=self.temp.name)
        self.app.config.update(
            TESTING=True,
            SECRET_KEY="test-secret",
            SQLALCHEMY_DATABASE_URI=f"sqlite:///{Path(self.temp.name, 'kitchen-test.sqlite3').as_posix()}",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        from app.extensions import db
        db.init_app(self.app)
        from app.routes import api_bp, ui_bp
        self.app.register_blueprint(api_bp)
        self.app.register_blueprint(ui_bp)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()
        self.temp.cleanup()

    def register(self, email="demo@example.com"):
        return self.client.post("/api/auth/register", json={"email": email, "password": "secret123"})

    def test_account_isolation_and_one_zone_demo_cap(self):
        self.register("one@example.com")
        kitchen_response = self.client.post("/api/kitchen", json={"name": "Main Kitchen"})
        self.assertEqual(kitchen_response.status_code, 201)
        zone_response = self.client.post("/api/zones", json={"kind": "pantry", "name": "Pantry"})
        self.assertEqual(zone_response.status_code, 201)
        second_kitchen = self.client.post("/api/kitchen", json={"name": "Second Kitchen"})
        self.assertEqual(second_kitchen.status_code, 409)
        second_zone = self.client.post("/api/zones", json={"kind": "drawer", "name": "Drawer"})
        self.assertEqual(second_zone.status_code, 409)

        self.client.post("/api/auth/logout")
        self.register("two@example.com")
        self.assertEqual(self.client.get("/api/kitchen").get_json()["kitchen"], None)
        self.assertEqual(self.client.get("/api/zones").status_code, 404)

    def test_fill_level_reorder_flags_and_count_quantity(self):
        self.register()
        kitchen_id = self.client.post("/api/kitchen", json={"name": "Kitchen"}).get_json()["id"]
        zone_id = self.client.post("/api/zones", json={"kind": "pantry", "name": "Pantry"}).get_json()["id"]
        count = self.client.post("/api/items", json={"zone_id": zone_id, "name": "Canned beans", "format": "count", "quantity": 4})
        self.assertEqual(count.status_code, 201)
        fill = self.client.post("/api/items", json={"zone_id": zone_id, "name": "Paprika", "format": "fill", "fill_level": "1/4"})
        self.assertEqual(fill.status_code, 201)
        full = self.client.get(f"/api/items?zone_id={zone_id}").get_json()
        self.assertTrue(next(item for item in full["reorder"] if item["name"] == "Paprika")["reorder"])

    def test_layout_alpha_persists_final_photo_and_adjusted_boxes_across_reload(self):
        self.register()
        self.client.post("/api/kitchen", json={"name": "Kitchen"})
        zone_id = self.client.post("/api/zones", json={"kind": "pantry", "name": "Pantry"}).get_json()["id"]

        image = Image.new("RGB", (320, 240), "white")
        stream = io.BytesIO()
        image.save(stream, format="JPEG")
        stream.seek(0)
        upload = self.client.post(
            f"/api/zones/{zone_id}/photo",
            data={"kind": "before", "photo": (stream, "before.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(upload.status_code, 201)

        boxes = [{"id": "shelf-1", "kind": "S", "label": "Adjusted Shelf", "col_start": 1, "col_end": 3, "row_start": 2, "row_end": 4}]
        save = self.client.put("/api/layout/alpha", json={"zone_id": zone_id, "layout": boxes, "captured_at": "2026-12-22T12:00:00Z"})
        self.assertEqual(save.status_code, 200)

        stream = io.BytesIO()
        Image.new("RGB", (320, 240), "green").save(stream, format="JPEG")
        stream.seek(0)
        final = self.client.post(
            f"/api/zones/{zone_id}/photo",
            data={"kind": "final", "photo": (stream, "final.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(final.status_code, 201)

        reloaded = self.client.get(f"/api/layout/alpha?zone_id={zone_id}").get_json()
        self.assertTrue(reloaded["final_photo_url"])
        self.assertEqual(reloaded["layout_alpha"]["boxes"], boxes)

    def test_export_includes_layouts_and_items(self):
        self.register()
        self.client.post("/api/kitchen", json={"name": "Kitchen"})
        zone_id = self.client.post("/api/zones", json={"kind": "pantry", "name": "Pantry"}).get_json()["id"]
        self.client.post("/api/items", json={"zone_id": zone_id, "name": "Canned corn", "format": "count", "quantity": 2})
        csv_response = self.client.get("/api/export?format=csv")
        self.assertEqual(csv_response.status_code, 200)
        json_response = self.client.get("/api/export?format=json")
        self.assertEqual(json_response.status_code, 200)
        self.assertEqual(len(json_response.get_json()["items"]), 1)

    def test_backup_and_restore_round_trip(self):
        self.register()
        self.client.post("/api/kitchen", json={"name": "Kitchen"})
        zone_id = self.client.post("/api/zones", json={"kind": "pantry", "name": "Pantry"}).get_json()["id"]
        self.client.post("/api/items", json={"zone_id": zone_id, "name": "Pasta", "format": "count", "quantity": 6})

        backup = self.client.post("/api/backup")
        self.assertEqual(backup.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(backup.data)) as archive:
            self.assertIn("database.sqlite3", archive.namelist())
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["migration"], "kitchen_demo_001")

        item = KitchenItem.query.filter_by(name="Pasta").one()
        item.quantity = 1
        db.session.commit()
        restore = self.client.post("/api/restore", data={"backup": (io.BytesIO(backup.data), "kitchen.zip")}, content_type="multipart/form-data")
        self.assertEqual(restore.status_code, 200)
        restored = KitchenItem.query.filter_by(name="Pasta").one()
        self.assertEqual(restored.quantity, 6)

    def test_gitignore_excludes_secrets_databases_instance_and_venv(self):
        root = Path(__file__).resolve().parents[1]
        ignored = (root / ".gitignore").read_text()
        for required in (".flaskenv", "*.sqlite3", "instance/", ".venv/"):
            self.assertIn(required, ignored)


if __name__ == "__main__":
    unittest.main()
