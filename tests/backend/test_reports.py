"""
Tests for the report endpoints and their filters.
"""
import pytest

import main


class TestQuarterlyReports:
    def test_unfiltered_totals_match_orders(self, client):
        data = client.get("/api/reports/quarterly").json()
        assert sum(q["total_orders"] for q in data) == len(main.orders)
        assert sum(q["total_revenue"] for q in data) == pytest.approx(
            sum(o["total_value"] for o in main.orders)
        )

    def test_status_filter_narrows_results(self, client):
        data = client.get("/api/reports/quarterly", params={"status": "Delivered"}).json()
        expected = len([o for o in main.orders if o["status"] == "Delivered"])
        assert sum(q["total_orders"] for q in data) == expected
        # Every remaining order is delivered, so the fulfillment rate is 100 everywhere
        assert all(q["fulfillment_rate"] == 100.0 for q in data)

    def test_warehouse_filter_narrows_results(self, client):
        warehouse = main.orders[0]["warehouse"]
        data = client.get("/api/reports/quarterly", params={"warehouse": warehouse}).json()
        expected = len([o for o in main.orders if o.get("warehouse") == warehouse])
        assert sum(q["total_orders"] for q in data) == expected

    def test_quarter_filter_returns_only_that_quarter(self, client):
        data = client.get("/api/reports/quarterly", params={"month": "Q1-2025"}).json()
        assert [q["quarter"] for q in data] == ["Q1-2025"]

    def test_single_month_filter_returns_the_whole_containing_quarter(self, client):
        quarter = client.get("/api/reports/quarterly", params={"month": "Q1-2025"}).json()
        march = client.get("/api/reports/quarterly", params={"month": "2025-03"}).json()
        assert march == quarter

    def test_filter_with_no_matches_returns_empty_list(self, client):
        assert client.get("/api/reports/quarterly", params={"category": "no-such-category"}).json() == []

    def test_quarters_are_sorted_chronologically_across_years(self, client, monkeypatch):
        sample = [
            {"order_date": "2026-01-15", "total_value": 10, "status": "Delivered"},
            {"order_date": "2025-11-02", "total_value": 20, "status": "Delivered"},
            {"order_date": "2025-04-09", "total_value": 30, "status": "Processing"},
        ]
        monkeypatch.setattr(main, "orders", sample)
        data = client.get("/api/reports/quarterly").json()
        assert [q["quarter"] for q in data] == ["Q2-2025", "Q4-2025", "Q1-2026"]

    def test_order_with_unreadable_date_is_skipped(self, client, monkeypatch):
        sample = [
            {"order_date": "not-a-date", "total_value": 10, "status": "Delivered"},
            {"order_date": "2025-02-01", "total_value": 20, "status": "Delivered"},
        ]
        monkeypatch.setattr(main, "orders", sample)
        data = client.get("/api/reports/quarterly").json()
        assert [q["quarter"] for q in data] == ["Q1-2025"]


class TestMonthlyTrends:
    def test_unfiltered_counts_match_orders(self, client):
        data = client.get("/api/reports/monthly-trends").json()
        assert sum(m["order_count"] for m in data) == len(main.orders)
        assert [m["month"] for m in data] == sorted(m["month"] for m in data)

    def test_month_filter_returns_only_that_month(self, client):
        data = client.get("/api/reports/monthly-trends", params={"month": "2025-03"}).json()
        assert [m["month"] for m in data] == ["2025-03"]

    def test_status_filter_narrows_results(self, client):
        data = client.get("/api/reports/monthly-trends", params={"status": "Delivered"}).json()
        expected = len([o for o in main.orders if o["status"] == "Delivered"])
        assert sum(m["order_count"] for m in data) == expected
