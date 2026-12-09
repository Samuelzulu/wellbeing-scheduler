"""
Tasks, events and plans belong to one student.

The study-deck endpoints got this treatment first; these tests hold the rest of
the API to the same rule. Another student's row answers 404, the same as a row
that does not exist, so nothing leaks about who owns what.
"""
import json

import pytest

from conftest import task_payload, event_payload, plan_payload, sign_in


@pytest.fixture(autouse=True)
def signed_in(client):
    sign_in(client)
    return client


def as_other_student(client) -> None:
    sign_in(client, "other@example.com")


def make_task(client, title: str = "Mine") -> int:
    return client.post("/tasks/", json=task_payload(title=title)).json()["id"]


def make_event(client, name: str = "Mine") -> int:
    return client.post("/events/", json=event_payload(name=name)).json()["id"]


class TestTokensAreRequired:
    @pytest.mark.parametrize("path,body", [
        ("/tasks/", None),
        ("/tasks/", task_payload()),
        ("/events/", None),
        ("/events/", event_payload()),
        ("/plans/", None),
        ("/plans/generate", plan_payload()),
        ("/mentor/advice", {"question": "Hi"}),
    ])
    def test_endpoint_answers_401_without_a_token(self, client, path, body):
        client.headers.pop("Authorization", None)
        response = client.post(path, json=body) if body else client.get(path)
        assert response.status_code == 401


class TestTaskOwnership:
    def test_the_task_is_stored_under_the_signed_in_student(self, client, db):
        from src.database.models import TaskORM, UserORM
        make_task(client)
        student = db.query(UserORM).filter(
            UserORM.email == "student@example.com").one()
        assert db.query(TaskORM).one().user_id == student.id

    def test_list_shows_only_my_tasks(self, client):
        make_task(client, "Mine")
        as_other_student(client)
        make_task(client, "Theirs")

        titles = [t["title"] for t in client.get("/tasks/").json()]

        assert titles == ["Theirs"]

    def test_other_student_cannot_read_the_task(self, client):
        task_id = make_task(client)
        as_other_student(client)
        assert client.get(f"/tasks/{task_id}").status_code == 404

    def test_other_student_cannot_change_the_task(self, client):
        task_id = make_task(client)
        as_other_student(client)
        response = client.patch(f"/tasks/{task_id}", json={"title": "Hijacked"})
        assert response.status_code == 404

    def test_other_student_cannot_delete_the_task(self, client):
        task_id = make_task(client)
        as_other_student(client)
        assert client.delete(f"/tasks/{task_id}").status_code == 404


class TestEventOwnership:
    def test_list_shows_only_my_events(self, client):
        make_event(client, "Mine")
        as_other_student(client)
        make_event(client, "Theirs")

        names = [e["name"] for e in client.get("/events/").json()]

        assert names == ["Theirs"]

    def test_other_student_cannot_read_the_event(self, client):
        event_id = make_event(client)
        as_other_student(client)
        assert client.get(f"/events/{event_id}").status_code == 404

    def test_other_student_cannot_delete_the_event(self, client):
        event_id = make_event(client)
        as_other_student(client)
        assert client.delete(f"/events/{event_id}").status_code == 404


class TestPlanOwnership:
    def test_the_plan_is_stored_under_the_signed_in_student(self, client, db):
        from src.database.models import PlanORM, UserORM
        client.post("/plans/generate", json=plan_payload())
        student = db.query(UserORM).filter(
            UserORM.email == "student@example.com").one()
        assert db.query(PlanORM).one().user_id == student.id

    def test_list_shows_only_my_plans(self, client):
        client.post("/plans/generate", json=plan_payload())
        as_other_student(client)
        client.post("/plans/generate", json=plan_payload())

        assert len(client.get("/plans/").json()) == 1

    def test_other_student_cannot_read_the_plan(self, client):
        plan_id = client.post("/plans/generate", json=plan_payload()).json()["id"]
        as_other_student(client)
        assert client.get(f"/plans/{plan_id}").status_code == 404

    def test_a_plan_uses_only_my_tasks(self, client):
        make_task(client, "My essay")
        as_other_student(client)

        plan = client.post("/plans/generate", json=plan_payload()).json()

        categories = [b["category"] for b in plan["blocks"]]
        assert not any(c.startswith("study:") for c in categories)


class TestImportOwnership:
    """Bulk upload writes the owner too, not just the single-row endpoints."""

    @staticmethod
    def tasks_csv() -> dict:
        return {"file": (
            "tasks.csv",
            "title,estimated_minutes,priority,due_date\n"
            "Imported essay,90,4,2099-01-01\n",
            "text/csv",
        )}

    @staticmethod
    def events_json() -> dict:
        return {"file": (
            "events.json",
            json.dumps([{
                "name": "Imported lab", "date": "2099-06-02",
                "start_time": "09:00:00", "end_time": "10:00:00",
                "category": "lab",
            }]),
            "application/json",
        )}

    def test_imported_tasks_belong_to_the_signed_in_student(self, client, db):
        from src.database.models import TaskORM, UserORM

        response = client.post("/import/tasks", files=self.tasks_csv())

        assert response.status_code == 200
        assert response.json()["created"] == 1
        student = db.query(UserORM).filter(
            UserORM.email == "student@example.com").one()
        assert db.query(TaskORM).one().user_id == student.id

    def test_imported_events_belong_to_the_signed_in_student(self, client, db):
        from src.database.models import EventORM, UserORM

        response = client.post("/import/events", files=self.events_json())

        assert response.status_code == 200
        assert response.json()["created"] == 1
        student = db.query(UserORM).filter(
            UserORM.email == "student@example.com").one()
        assert db.query(EventORM).one().user_id == student.id

    def test_another_student_does_not_see_the_imported_tasks(self, client):
        client.post("/import/tasks", files=self.tasks_csv())
        as_other_student(client)

        assert client.get("/tasks/").json() == []

    def test_another_student_does_not_see_the_imported_events(self, client):
        client.post("/import/events", files=self.events_json())
        as_other_student(client)

        assert client.get("/events/").json() == []

    def test_import_needs_a_token(self, client):
        client.headers.pop("Authorization", None)
        assert client.post("/import/tasks",
                           files=self.tasks_csv()).status_code == 401


class TestMentorOwnsAPlan:
    def test_other_students_plan_is_not_found(self, client):
        plan_id = client.post("/plans/generate", json=plan_payload()).json()["id"]
        as_other_student(client)

        response = client.post("/mentor/advice",
                               json={"plan_id": plan_id, "question": "Hi"})

        assert response.status_code == 404

    def test_no_plan_at_all_is_still_a_404(self, client):
        as_other_student(client)
        response = client.post("/mentor/advice", json={"question": "Hi"})
        assert response.status_code == 404
