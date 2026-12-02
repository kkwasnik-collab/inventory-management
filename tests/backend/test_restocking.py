"""
Tests for restocking order endpoints.
"""
import pytest
from datetime import datetime

import main


@pytest.fixture(autouse=True)
def clean_restock_orders():
    """Keep the live in-memory order list untouched by these tests."""
    main.restock_orders.clear()
    yield
    main.restock_orders.clear()


def _forecast_for(sku):
    return next(f for f in main.demand_forecasts if f["item_sku"] == sku)


def _orderable_skus(n):
    """SKUs whose forecast has the cost and lead time the server requires."""
    skus = [f["item_sku"] for f in main.demand_forecasts
            if f.get("unit_cost") is not None and f.get("lead_time_days") is not None]
    assert len(skus) >= n
    return skus[:n]


class TestCreateRestockOrder:
    def test_success_computes_totals_lead_time_and_eta(self, client):
        sku_a, sku_b = _orderable_skus(2)
        response = client.post("/api/restocking/orders", json={
            "items": [{"sku": sku_a, "quantity": 10}, {"sku": sku_b, "quantity": 3}]
        })
        assert response.status_code == 201

        order = response.json()
        fa, fb = _forecast_for(sku_a), _forecast_for(sku_b)
        assert order["id"] == "1"
        assert order["order_number"].startswith("RST-")
        assert order["total_cost"] == pytest.approx(10 * fa["unit_cost"] + 3 * fb["unit_cost"], abs=0.01)
        assert order["lead_time_days"] == max(fa["lead_time_days"], fb["lead_time_days"])

        submitted = datetime.fromisoformat(order["submitted_date"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert (expected - submitted).days == order["lead_time_days"]
        assert [i["sku"] for i in order["items"]] == [sku_a, sku_b]

    def test_empty_items_rejected(self, client):
        response = client.post("/api/restocking/orders", json={"items": []})
        assert response.status_code == 400

    def test_unknown_sku_rejected(self, client):
        response = client.post("/api/restocking/orders", json={
            "items": [{"sku": "NOPE-000", "quantity": 1}]
        })
        assert response.status_code == 404

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_non_positive_quantity_rejected(self, client, quantity):
        (sku,) = _orderable_skus(1)
        response = client.post("/api/restocking/orders", json={
            "items": [{"sku": sku, "quantity": quantity}]
        })
        assert response.status_code == 400

    def test_duplicate_sku_rejected(self, client):
        (sku,) = _orderable_skus(1)
        response = client.post("/api/restocking/orders", json={
            "items": [{"sku": sku, "quantity": 1}, {"sku": sku, "quantity": 2}]
        })
        assert response.status_code == 400
        assert main.restock_orders == []

    def test_too_large_quantity_rejected(self, client):
        (sku,) = _orderable_skus(1)
        for quantity in (main.MAX_RESTOCK_QUANTITY + 1, 10 ** 30):
            response = client.post("/api/restocking/orders", json={
                "items": [{"sku": sku, "quantity": quantity}]
            })
            assert response.status_code == 400
        assert main.restock_orders == []

    @pytest.mark.parametrize("missing_field", ["unit_cost", "lead_time_days"])
    def test_forecast_without_cost_data_rejected(self, client, monkeypatch, missing_field):
        (sku,) = _orderable_skus(1)
        # Swap in a copy of the forecasts with one field cleared; monkeypatch restores the real list
        patched = [dict(f, **{missing_field: None}) if f["item_sku"] == sku else f
                   for f in main.demand_forecasts]
        monkeypatch.setattr(main, "demand_forecasts", patched)
        response = client.post("/api/restocking/orders", json={"items": [{"sku": sku, "quantity": 1}]})
        assert response.status_code == 400
        assert main.restock_orders == []


class TestGetRestockOrders:
    def test_empty_list(self, client):
        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_newest_first(self, client):
        (sku,) = _orderable_skus(1)
        for qty in (1, 2, 3):
            assert client.post("/api/restocking/orders", json={
                "items": [{"sku": sku, "quantity": qty}]
            }).status_code == 201

        orders = client.get("/api/restocking/orders").json()
        assert [o["id"] for o in orders] == ["3", "2", "1"]
        assert [o["items"][0]["quantity"] for o in orders] == [3, 2, 1]
