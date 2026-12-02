"""
Tests for task endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clean_tasks():
    """Keep the live in-memory task list untouched by these tests."""
    main.tasks.clear()
    yield
    main.tasks.clear()


def _create(client, **overrides):
    body = {"title": "Check Q4 stock", "priority": "high", "dueDate": "2030-01-15"}
    body.update(overrides)
    return client.post("/api/tasks", json=body)


class TestTasks:
    def test_list_starts_empty(self, client):
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_returns_201_and_pending_task(self, client):
        response = _create(client)
        assert response.status_code == 201
        task = response.json()
        assert task["title"] == "Check Q4 stock"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2030-01-15"
        assert task["status"] == "pending"
        # API ids stay clear of the client's demo task ids (1-4)
        assert task["id"] >= 1000

    def test_list_is_newest_first(self, client):
        first = _create(client, title="first").json()
        second = _create(client, title="second").json()
        ids = [t["id"] for t in client.get("/api/tasks").json()]
        assert ids == [second["id"], first["id"]]

    def test_title_is_trimmed(self, client):
        assert _create(client, title="  spaced  ").json()["title"] == "spaced"

    @pytest.mark.parametrize("overrides", [
        {"title": "   "},
        {"title": "x" * 201},
        {"dueDate": "15/01/2030"},
        {"dueDate": "2030-02-31"},
    ])
    def test_invalid_input_returns_400(self, client, overrides):
        assert _create(client, **overrides).status_code == 400

    def test_invalid_priority_returns_422(self, client):
        assert _create(client, priority="urgent").status_code == 422

    def test_toggle_flips_status_both_ways(self, client):
        task_id = _create(client).json()["id"]
        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "completed"
        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "pending"

    def test_toggle_unknown_returns_404(self, client):
        assert client.patch("/api/tasks/99999").status_code == 404

    def test_delete_removes_task(self, client):
        task_id = _create(client).json()["id"]
        assert client.delete(f"/api/tasks/{task_id}").status_code == 200
        assert client.get("/api/tasks").json() == []
        assert client.delete(f"/api/tasks/{task_id}").status_code == 404

    def test_ids_are_not_reused_after_delete(self, client):
        first = _create(client).json()["id"]
        client.delete(f"/api/tasks/{first}")
        assert _create(client).json()["id"] != first

    def test_unpadded_due_date_is_stored_zero_padded(self, client):
        assert _create(client, dueDate="2030-1-5").json()["dueDate"] == "2030-01-05"
