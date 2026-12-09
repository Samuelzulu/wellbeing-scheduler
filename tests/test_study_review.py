import json
import os
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.api.schemas import CardResponse
from src.database.models import StudyCardORM, StudyDeckORM, StudyReviewORM, UserORM
from src.review import (
    DEFAULT_EASE,
    GRADES,
    MAX_EASE,
    MIN_EASE,
    REVIEW_INTERVALS,
    next_schedule,
    steps_for_dates,
)

TODAY = date.today()


def _fake_response(text: str) -> MagicMock:
    content = MagicMock()
    content.text = text
    usage = MagicMock()
    usage.output_tokens = 42
    response = MagicMock()
    response.content = [content]
    response.usage = usage
    return response


@contextmanager
def fake_model(text: str):
    """Patch the Anthropic client so no credits or network are needed."""
    client = MagicMock()
    client.messages.create.return_value = _fake_response(text)
    with patch("src.llm.anthropic.Anthropic", return_value=client), \
            patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}):
        yield client


def _sign_in_as(client, email: str = "student@example.com") -> None:
    response = client.post("/auth/register",
                           json={"email": email, "password": "password123"})
    assert response.status_code == 201
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


@pytest.fixture(autouse=True)
def signed_in(client):
    """Decks belong to a student, so every test here acts as one."""
    _sign_in_as(client)
    return client


def cards_json(count: int = 3) -> str:
    return json.dumps([
        {"front": f"Q{i}", "back": f"A{i}", "technique": "retrieval_practice",
         "difficulty": "medium"}
        for i in range(count)
    ])


def make_deck(client, count: int = 1) -> dict:
    """Generate a flashcard deck through the API and return the response body."""
    with fake_model(cards_json(count)):
        response = client.post(
            "/study/generate",
            json={"kind": "flashcards", "topic": "Enzymes", "count": count},
        )
    assert response.status_code == 200
    return response.json()


# scheduling rules
class TestNextSchedule:
    def test_good_climbs_one_rung(self):
        assert next_schedule(0, DEFAULT_EASE, "good") == (3, 1, DEFAULT_EASE)

    def test_again_drops_to_tomorrow(self):
        days, step, ease = next_schedule(3, DEFAULT_EASE, "again")
        assert (days, step) == (1, 0)
        assert ease < DEFAULT_EASE

    def test_hard_holds_the_rung(self):
        assert next_schedule(2, DEFAULT_EASE, "hard") == (7, 2, 2.35)

    def test_easy_stretches_the_interval(self):
        days, step, ease = next_schedule(3, DEFAULT_EASE, "easy")
        assert ease > DEFAULT_EASE
        assert days > REVIEW_INTERVALS[3]
        assert step == 4

    def test_ease_is_clamped(self):
        assert next_schedule(1, MAX_EASE, "easy")[2] == MAX_EASE
        assert next_schedule(1, MIN_EASE, "again")[2] == MIN_EASE

    def test_ladder_tops_out(self):
        days, step, _ = next_schedule(REVIEW_INTERVALS.index(35), DEFAULT_EASE, "good")
        assert days == 35
        assert step == len(REVIEW_INTERVALS) - 1

    def test_interval_is_never_below_one_day(self):
        for grade in GRADES:
            assert next_schedule(0, MIN_EASE, grade)[0] >= 1

    def test_rejects_unknown_grade(self):
        with pytest.raises(ValueError, match="Unknown grade"):
            next_schedule(1, DEFAULT_EASE, "perfect")

    def test_study_module_still_exports_the_ladder(self):
        from src.study import REVIEW_INTERVALS as ladder
        assert ladder == REVIEW_INTERVALS


# placing a whole generated deck
class TestStepsForDates:
    def test_a_today_anchored_deck_walks_the_ladder(self):
        dates = [TODAY + timedelta(days=days) for days in REVIEW_INTERVALS]
        assert steps_for_dates(dates) == [0, 1, 2, 3, 4]

    def test_a_future_deck_keeps_the_same_spread(self):
        start = TODAY + timedelta(days=30)
        dates = [start + timedelta(days=days) for days in REVIEW_INTERVALS]
        assert steps_for_dates(dates) == [0, 1, 2, 3, 4]

    def test_a_date_off_the_ladder_takes_the_nearest_rung(self):
        start = TODAY + timedelta(days=30)
        assert steps_for_dates([start + timedelta(days=1),
                                start + timedelta(days=10)]) == [0, 2]

    def test_the_order_of_the_dates_does_not_matter(self):
        start = TODAY + timedelta(days=5)
        dates = [start + timedelta(days=days) for days in (7, 1, 35, 3)]
        assert steps_for_dates(dates) == [2, 0, 4, 1]

    def test_no_dates_means_no_rungs(self):
        assert steps_for_dates([]) == []


# generation now persists the deck
class TestGeneratePersistsDeck:
    def test_flashcards_come_back_with_a_deck_and_card_ids(self, client):
        body = make_deck(client, count=3)
        assert body["deck_id"]
        assert all(card["id"] for card in body["cards"])

    def test_deck_and_cards_are_written_to_the_database(self, client, db):
        body = make_deck(client, count=3)
        assert db.query(StudyDeckORM).count() == 1
        deck = db.query(StudyDeckORM).one()
        assert deck.id == body["deck_id"]
        assert deck.topic == "Enzymes"

        cards = db.query(StudyCardORM).all()
        assert len(cards) == 3
        assert {c.front for c in cards} == {"Q0", "Q1", "Q2"}
        assert {c.id for c in cards} == {c["id"] for c in body["cards"]}

    def test_new_cards_start_on_the_rung_their_due_date_names(self, client, db):
        make_deck(client, count=3)  # due today+1, today+3, today+7
        cards = db.query(StudyCardORM).order_by(StudyCardORM.due_on).all()
        assert [REVIEW_INTERVALS[card.interval_step] for card in cards] == [1, 3, 7]
        for card in cards:
            assert card.ease == DEFAULT_EASE
            assert card.due_on == TODAY + timedelta(days=REVIEW_INTERVALS[card.interval_step])

    def test_cards_for_a_future_start_keep_the_generated_spread(self, client, db):
        start = TODAY + timedelta(days=30)
        with fake_model(cards_json(5)):
            response = client.post("/study/generate", json={
                "kind": "flashcards", "topic": "Enzymes", "count": 5,
                "start_date": start.isoformat(),
            })
        assert response.status_code == 200

        cards = db.query(StudyCardORM).order_by(StudyCardORM.due_on).all()
        assert [card.interval_step for card in cards] == [0, 1, 2, 3, 4]
        for card in cards:
            offset = card.due_on - start
            assert offset == timedelta(days=REVIEW_INTERVALS[card.interval_step])

    def test_notes_are_not_persisted(self, client, db):
        with fake_model("## The one-sentence idea\nEnzymes lower activation energy."):
            response = client.post("/study/generate",
                                   json={"kind": "notes", "topic": "Enzymes"})
        assert response.status_code == 200
        assert response.json()["deck_id"] is None
        assert db.query(StudyDeckORM).count() == 0


# what is due
class TestDueCards:
    def test_lists_cards_due_up_to_the_given_day(self, client):
        body = make_deck(client, count=3)  # due today+1, today+3, today+7
        on = (TODAY + timedelta(days=3)).isoformat()

        response = client.get(f"/study/decks/{body['deck_id']}/due", params={"on": on})

        assert response.status_code == 200
        cards = response.json()["cards"]
        assert len(cards) == 2
        assert [c["due_on"] for c in cards] == sorted(c["due_on"] for c in cards)

    def test_defaults_to_today(self, client):
        body = make_deck(client, count=1)  # the first review is tomorrow
        response = client.get(f"/study/decks/{body['deck_id']}/due")
        assert response.status_code == 200
        assert response.json()["cards"] == []

    def test_names_the_deck_and_the_day(self, client):
        body = make_deck(client, count=1)
        payload = client.get(f"/study/decks/{body['deck_id']}/due").json()
        assert payload["deck_id"] == body["deck_id"]
        assert payload["topic"] == "Enzymes"
        assert payload["on"] == TODAY.isoformat()

    def test_unknown_deck_returns_404(self, client):
        assert client.get("/study/decks/999/due").status_code == 404


# grading
class TestReviewEndpoint:
    def test_grades_and_reschedules_a_card(self, client):
        body = make_deck(client, count=1)
        card_id = body["cards"][0]["id"]

        response = client.post("/study/review", json={
            "card_id": card_id, "grade": "good", "session_minutes": 25,
        })

        assert response.status_code == 200
        payload = response.json()
        assert payload["card_id"] == card_id
        assert payload["deck_id"] == body["deck_id"]
        assert payload["interval_days"] == 3
        assert payload["due_on"] == (TODAY + timedelta(days=3)).isoformat()
        assert payload["ease"] == DEFAULT_EASE

    def test_the_card_row_is_rescheduled(self, client, db):
        body = make_deck(client, count=1)
        client.post("/study/review",
                    json={"card_id": body["cards"][0]["id"], "grade": "good"})

        card = db.query(StudyCardORM).one()
        assert card.due_on == TODAY + timedelta(days=3)
        assert card.interval_step == 1

    def test_outcome_is_logged_with_technique_and_session_length(self, client, db):
        body = make_deck(client, count=1)
        client.post("/study/review", json={
            "card_id": body["cards"][0]["id"], "grade": "hard", "session_minutes": 12,
        })

        entry = db.query(StudyReviewORM).one()
        assert entry.card_id == body["cards"][0]["id"]
        assert entry.technique == "retrieval_practice"
        assert entry.grade == "hard"
        assert entry.session_minutes == 12
        assert entry.interval_days == 1  # "hard" on the bottom rung repeats tomorrow
        assert entry.reviewed_at is not None

    def test_every_review_appends_a_row(self, client, db):
        body = make_deck(client, count=1)
        card_id = body["cards"][0]["id"]
        for grade in ("again", "hard", "good"):
            client.post("/study/review", json={"card_id": card_id, "grade": grade})

        rows = db.query(StudyReviewORM).order_by(StudyReviewORM.id).all()
        assert [row.grade for row in rows] == ["again", "hard", "good"]

    def test_a_graded_card_leaves_the_due_list(self, client):
        body = make_deck(client, count=1)
        client.post("/study/review",
                    json={"card_id": body["cards"][0]["id"], "grade": "good"})

        on = (TODAY + timedelta(days=2)).isoformat()
        payload = client.get(f"/study/decks/{body['deck_id']}/due",
                             params={"on": on}).json()
        assert payload["cards"] == []

    def test_grading_a_later_card_climbs_from_its_own_rung(self, client):
        body = make_deck(client, count=3)  # due today+1, today+3, today+7
        seventh = next(card for card in body["cards"]
                       if card["review_on"] == (TODAY + timedelta(days=7)).isoformat())

        payload = client.post("/study/review",
                              json={"card_id": seventh["id"], "grade": "good"}).json()

        # a card already due in 7 days waits 16 after a good review, not 3
        assert payload["interval_days"] == 16
        assert payload["due_on"] == (TODAY + timedelta(days=16)).isoformat()

    def test_grading_a_future_deck_card_climbs_from_its_rung(self, client):
        start = TODAY + timedelta(days=30)
        with fake_model(cards_json(3)):
            body = client.post("/study/generate", json={
                "kind": "flashcards", "topic": "Enzymes", "count": 3,
                "start_date": start.isoformat(),
            }).json()
        seventh = next(card for card in body["cards"]
                       if card["review_on"] == (start + timedelta(days=7)).isoformat())

        payload = client.post("/study/review",
                              json={"card_id": seventh["id"], "grade": "good"}).json()

        assert payload["interval_days"] == 16

# finding your decks again
class TestListDecks:
    def test_lists_a_generated_deck(self, client):
        body = make_deck(client, count=3)

        deck = client.get("/study/decks").json()[0]

        assert deck["id"] == body["deck_id"]
        assert deck["topic"] == "Enzymes"
        assert deck["card_count"] == 3

    def test_empty_for_a_new_student(self, client):
        assert client.get("/study/decks").json() == []

    def test_newest_deck_is_first(self, client):
        first = make_deck(client, count=1)["deck_id"]
        second = make_deck(client, count=1)["deck_id"]

        ids = [deck["id"] for deck in client.get("/study/decks").json()]

        assert ids == [second, first]

    def test_counts_the_cards_due_today(self, client, db):
        make_deck(client, count=2)
        card = db.query(StudyCardORM).first()
        card.due_on = TODAY  # a fresh deck starts tomorrow
        db.commit()

        assert client.get("/study/decks").json()[0]["due_count"] == 1

    def test_requires_a_token(self, client):
        client.headers.pop("Authorization", None)
        assert client.get("/study/decks").status_code == 401


# everything due, across decks
class TestDueEverywhere:
    def test_nothing_is_due_on_a_fresh_deck(self, client):
        make_deck(client, count=2)
        assert client.get("/study/due").json()["cards"] == []

    def test_collects_cards_from_every_deck(self, client):
        make_deck(client, count=1)
        make_deck(client, count=2)
        later = (TODAY + timedelta(days=30)).isoformat()

        cards = client.get("/study/due", params={"on": later}).json()["cards"]

        assert len(cards) == 3
        deck_ids = {deck["id"] for deck in client.get("/study/decks").json()}
        assert {card["deck_id"] for card in cards} == deck_ids

    def test_names_the_deck_and_the_day(self, client):
        body = make_deck(client, count=1)
        later = (TODAY + timedelta(days=30)).isoformat()

        payload = client.get("/study/due", params={"on": later}).json()

        assert payload["on"] == later
        assert payload["cards"][0]["deck_id"] == body["deck_id"]
        assert payload["cards"][0]["topic"] == "Enzymes"

    def test_soonest_card_is_first(self, client):
        make_deck(client, count=2)  # due today+1 and today+3
        later = (TODAY + timedelta(days=30)).isoformat()

        due_dates = [c["due_on"] for c in
                     client.get("/study/due", params={"on": later}).json()["cards"]]

        assert due_dates == sorted(due_dates)

    def test_carries_every_card_field(self, client):
        make_deck(client, count=1)
        later = (TODAY + timedelta(days=30)).isoformat()

        card = client.get("/study/due", params={"on": later}).json()["cards"][0]

        assert set(card) == set(CardResponse.model_fields) | {"deck_id", "topic"}

    def test_requires_a_token(self, client):
        client.headers.pop("Authorization", None)
        assert client.get("/study/due").status_code == 401


# deleting a deck
class TestDeleteDeck:
    def test_delete_returns_204(self, client):
        body = make_deck(client, count=1)
        assert client.delete(f"/study/decks/{body['deck_id']}").status_code == 204

    def test_deleted_deck_leaves_the_list(self, client):
        body = make_deck(client, count=1)
        client.delete(f"/study/decks/{body['deck_id']}")
        assert client.get("/study/decks").json() == []

    def test_its_cards_go_too(self, client, db):
        body = make_deck(client, count=3)
        client.delete(f"/study/decks/{body['deck_id']}")
        assert db.query(StudyCardORM).count() == 0

    def test_its_review_log_goes_too(self, client, db):
        body = make_deck(client, count=1)
        client.post("/study/review",
                    json={"card_id": body["cards"][0]["id"], "grade": "good"})
        assert db.query(StudyReviewORM).count() == 1

        client.delete(f"/study/decks/{body['deck_id']}")

        assert db.query(StudyReviewORM).count() == 0

    def test_unknown_deck_returns_404(self, client):
        assert client.delete("/study/decks/999").status_code == 404

    def test_requires_a_token(self, client):
        body = make_deck(client, count=1)
        client.headers.pop("Authorization", None)
        assert client.delete(f"/study/decks/{body['deck_id']}").status_code == 401


# ownership
class TestOwnership:
    def test_the_deck_belongs_to_the_signed_in_student(self, client, db):
        make_deck(client, count=1)
        deck = db.query(StudyDeckORM).one()
        student = db.query(UserORM).filter(
            UserORM.email == "student@example.com").one()
        assert deck.user_id == student.id

    def test_generate_requires_a_token(self, client):
        client.headers.pop("Authorization", None)
        response = client.post("/study/generate",
                               json={"kind": "flashcards", "topic": "Enzymes"})
        assert response.status_code == 401

    def test_due_requires_a_token(self, client):
        body = make_deck(client, count=1)
        client.headers.pop("Authorization", None)
        response = client.get(f"/study/decks/{body['deck_id']}/due")
        assert response.status_code == 401

    def test_review_requires_a_token(self, client):
        body = make_deck(client, count=1)
        client.headers.pop("Authorization", None)
        response = client.post("/study/review", json={
            "card_id": body["cards"][0]["id"], "grade": "good",
        })
        assert response.status_code == 401

    def test_techniques_stay_public(self, client):
        client.headers.pop("Authorization", None)
        assert client.get("/study/techniques").status_code == 200


    def test_another_student_cannot_see_the_deck(self, client):
        body = make_deck(client, count=1)
        _sign_in_as(client, "other@example.com")
        response = client.get(f"/study/decks/{body['deck_id']}/due")
        assert response.status_code == 404

    def test_another_student_cannot_grade_the_cards(self, client, db):
        body = make_deck(client, count=1)
        card_id = body["cards"][0]["id"]
        _sign_in_as(client, "other@example.com")

        response = client.post("/study/review",
                               json={"card_id": card_id, "grade": "good"})

        assert response.status_code == 404
        assert db.query(StudyReviewORM).count() == 0

    def test_the_deck_list_shows_only_my_decks(self, client):
        make_deck(client, count=1)
        _sign_in_as(client, "other@example.com")

        assert client.get("/study/decks").json() == []

    def test_due_finds_nothing_in_another_students_decks(self, client):
        make_deck(client, count=2)
        _sign_in_as(client, "other@example.com")
        later = (TODAY + timedelta(days=30)).isoformat()

        cards = client.get("/study/due", params={"on": later}).json()["cards"]

        assert cards == []

    def test_another_student_cannot_delete_the_deck(self, client, db):
        body = make_deck(client, count=1)
        _sign_in_as(client, "other@example.com")

        assert client.delete(f"/study/decks/{body['deck_id']}").status_code == 404
        assert db.query(StudyDeckORM).count() == 1

    def test_unknown_card_returns_404(self, client):
        response = client.post("/study/review",
                               json={"card_id": 999, "grade": "good"})
        assert response.status_code == 404

    def test_invalid_grade_returns_422(self, client):
        body = make_deck(client, count=1)
        response = client.post("/study/review", json={
            "card_id": body["cards"][0]["id"], "grade": "perfect",
        })
        assert response.status_code == 422

    def test_negative_session_minutes_returns_422(self, client):
        body = make_deck(client, count=1)
        response = client.post("/study/review", json={
            "card_id": body["cards"][0]["id"], "grade": "good", "session_minutes": -5,
        })
        assert response.status_code == 422
