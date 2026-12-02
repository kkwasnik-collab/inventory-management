"""
Tests for purchase order endpoints and the backlog purchase order flag.
"""
import pytest
from datetime import date, timedelta

import main


@pytest.fixture(autouse=True)
def clean_purchase_orders():
    """Start each test with no purchase orders and restore the original list afterwards."""
    saved = list(main.purchase_orders)
    main.purchase_orders.clear()
    yield
    main.purchase_orders[:] = saved


def _future(days=14):
    return (date.today() + timedelta(days=days)).isoformat()


def _body(**overrides):
    body = {
        "backlog_item_id": main.backlog_items[0]["id"],
        "supplier_name": "Acme Supply",
        "quantity": 350,
        "unit_cost": 12.5,
        "expected_delivery_date": _future(),
        "notes": "Rush if possible",
    }
    body.update(overrides)
    return body


class TestCreatePurchaseOrder:
    def test_success_returns_201_with_computed_fields(self, client):
        response = client.post("/api/purchase-orders", json=_body())
        assert response.status_code == 201
        po = response.json()
        assert po["id"].startswith(f"PO-{date.today().year}-")
        assert po["supplier_name"] == "Acme Supply"
        assert po["quantity"] == 350
        assert po["unit_cost"] == 12.5
        assert po["status"] == "Ordered"
        assert po["created_date"] == date.today().isoformat()
        assert po["notes"] == "Rush if possible"

    def test_get_by_backlog_item_returns_it(self, client):
        created = client.post("/api/purchase-orders", json=_body()).json()
        fetched = client.get(f"/api/purchase-orders/{created['backlog_item_id']}")
        assert fetched.status_code == 200
        assert fetched.json()["id"] == created["id"]

    def test_get_without_po_returns_404(self, client):
        assert client.get("/api/purchase-orders/1").status_code == 404

    def test_second_po_for_same_item_returns_409(self, client):
        assert client.post("/api/purchase-orders", json=_body()).status_code == 201
        assert client.post("/api/purchase-orders", json=_body()).status_code == 409

    def test_unknown_backlog_item_returns_404(self, client):
        assert client.post("/api/purchase-orders", json=_body(backlog_item_id="nope")).status_code == 404

    @pytest.mark.parametrize("overrides", [
        {"supplier_name": "   "},
        {"quantity": 0},
        {"quantity": -5},
        {"quantity": 1_000_001},
        {"unit_cost": -1},
        {"expected_delivery_date": "not-a-date"},
        {"expected_delivery_date": "2001-01-01"},
    ])
    def test_invalid_input_returns_400(self, client, overrides):
        assert client.post("/api/purchase-orders", json=_body(**overrides)).status_code == 400

    def test_missing_field_returns_422(self, client):
        body = _body()
        del body["supplier_name"]
        assert client.post("/api/purchase-orders", json=body).status_code == 422

    def test_blank_notes_are_stored_as_null(self, client):
        assert client.post("/api/purchase-orders", json=_body(notes="  ")).json()["notes"] is None


class TestBacklogPurchaseOrderFlag:
    def test_backlog_exposes_purchase_order_id(self, client):
        item_id = main.backlog_items[0]["id"]
        before = {i["id"]: i for i in client.get("/api/backlog").json()}
        assert before[item_id]["has_purchase_order"] is False
        assert before[item_id]["purchase_order_id"] is None

        po = client.post("/api/purchase-orders", json=_body()).json()
        after = {i["id"]: i for i in client.get("/api/backlog").json()}
        assert after[item_id]["has_purchase_order"] is True
        assert after[item_id]["purchase_order_id"] == po["id"]


class TestDateNormalisation:
    def test_unpadded_delivery_date_is_stored_zero_padded(self, client):
        response = client.post("/api/purchase-orders", json=_body(expected_delivery_date="2030-1-5"))
        assert response.status_code == 201
        assert response.json()["expected_delivery_date"] == "2030-01-05"
