from pathlib import Path

from fastapi.testclient import TestClient

from kitchen.app import create_app
from kitchen.config import Settings


def test_web_app_dashboard_and_mutations(tmp_path: Path) -> None:
    app = create_app(Settings(db_path=tmp_path / "test.db"))
    with TestClient(app) as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        home = client.get("/")
        assert home.status_code == 200
        assert "Простые" in home.text

        add_inv = client.post(
            "/inventory",
            data={"item_key": "eggs", "qty": "6", "unit": "шт"},
            follow_redirects=False,
        )
        assert add_inv.status_code == 303

        pantry = client.get("/?tab=pantry")
        assert pantry.status_code == 200
        assert "eggs" in pantry.text

        add_gear = client.post(
            "/gear",
            data={
                "gear_id": "air_fryer",
                "name": "Аэрогриль",
                "category": "appliance",
                "constraints": "4.5 л",
                "available": "1",
            },
            follow_redirects=False,
        )
        assert add_gear.status_code == 303

        pantry_with_gear = client.get("/?tab=pantry")
        assert "Аэрогриль" in pantry_with_gear.text

        edit_gear = client.post(
            "/gear",
            data={
                "gear_id": "air_fryer",
                "name": "Аэрогриль XL",
                "category": "appliance",
                "constraints": "6 л",
                "available": "1",
            },
            follow_redirects=False,
        )
        assert edit_gear.status_code == 303
        assert "Аэрогриль XL" in client.get("/?tab=pantry").text

        del_gear = client.post(
            "/gear/air_fryer/delete",
            follow_redirects=False,
        )
        assert del_gear.status_code == 303
        assert "Аэрогриль XL" not in client.get("/?tab=pantry").text

        toggle = client.post(
            "/gear/oven/toggle",
            data={"available": "0"},
            follow_redirects=False,
        )
        assert toggle.status_code == 303

        menu_json = client.get("/api/menu")
        assert menu_json.status_code == 200
        tier_3_ids = {item["id"] for item in menu_json.json()["3"]}
        assert "baked_chicken_potatoes" not in tier_3_ids

        hide = client.post(
            "/recipes/syrniki_classic/hide",
            follow_redirects=False,
        )
        assert hide.status_code == 303
        assert "Домашние сырники" not in client.get("/?tab=menu").text
        assert "Домашние сырники" in client.get("/?tab=menu&show=hidden").text

        unhide = client.post(
            "/recipes/syrniki_classic/unhide",
            follow_redirects=False,
        )
        assert unhide.status_code == 303
        assert "Домашние сырники" in client.get("/?tab=menu").text
