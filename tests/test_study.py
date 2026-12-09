import json
import os
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.study import (
    BLOOM_LEVELS,
    REVIEW_INTERVALS,
    SUPPORTED_KINDS,
    build_prompt,
    extract_json,
    generate_material,
    get_techniques,
    schedule_reviews,
)
from src.techniques import (
    FUNDAMENTAL_IDS,
    LOW_UTILITY_EVIDENCE,
    TECHNIQUE_BY_ID,
    TECHNIQUES,
    select_techniques,
)

START = date(2099, 6, 2)  # a fixed Tuesday, so review dates are deterministic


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


def cards_json(count: int = 3) -> str:
    return json.dumps([
        {"front": f"Q{i}", "back": f"A{i}", "technique": "retrieval_practice",
         "difficulty": "medium"}
        for i in range(count)
    ])


def questions_json() -> str:
    return json.dumps([
        {"question": "What is an enzyme?", "answer": "A protein catalyst.",
         "bloom": "remember", "technique": "retrieval_practice"},
        {"question": "Apply this to a pH change.", "answer": "Denaturation.",
         "bloom": "apply", "technique": "interleaving"},
    ])


# knowledge base
class TestTechniqueKnowledgeBase:
    def test_ids_are_unique(self):
        ids = [t.id for t in TECHNIQUES]
        assert len(ids) == len(set(ids))

    def test_fundamentals_exist(self):
        for tid in FUNDAMENTAL_IDS:
            assert tid in TECHNIQUE_BY_ID

    def test_every_technique_is_complete(self):
        for t in TECHNIQUES:
            assert t.summary and t.steps and t.tags and t.directive
            assert t.evidence in ("strong", "moderate", "practitioner")

    def test_retrieval_practice_has_strong_evidence(self):
        assert TECHNIQUE_BY_ID["retrieval_practice"].evidence == "strong"

    def test_low_utility_practices_are_named(self):
        joined = " ".join(practice for practice, _ in LOW_UTILITY_EVIDENCE).lower()
        assert "re-reading" in joined
        assert "highlighting" in joined

    def test_get_techniques_serialises_for_api(self):
        items = get_techniques()
        assert len(items) == len(TECHNIQUES)
        assert set(items[0]) == {"id", "name", "evidence", "citation", "summary", "best_for"}
        assert isinstance(items[0]["best_for"], list)


# selection
class TestSelectTechniques:
    def test_fundamentals_always_lead(self):
        chosen = select_techniques("Photosynthesis", limit=4)
        assert [t.id for t in chosen[:2]] == list(FUNDAMENTAL_IDS)

    def test_respects_limit(self):
        assert len(select_techniques("maths coding", limit=3)) == 3

    def test_matches_problem_solving_context(self):
        ids = [t.id for t in select_techniques("math problem-solving coding practice", limit=4)]
        assert "interleaving" in ids or "worked_example_fading" in ids

    def test_matches_reading_context(self):
        ids = [t.id for t in select_techniques("textbook chapter reading", limit=4)]
        assert "sq3r" in ids or "elaborative_interrogation" in ids

    def test_matches_visual_context(self):
        ids = [t.id for t in select_techniques("biology process diagram", limit=4)]
        assert "dual_coding" in ids

    def test_empty_context_still_returns_techniques(self):
        assert len(select_techniques("", limit=4)) == 4

    def test_is_deterministic(self):
        first = [t.id for t in select_techniques("chemistry exam", limit=4)]
        second = [t.id for t in select_techniques("chemistry exam", limit=4)]
        assert first == second


# prompt construction
class TestBuildPrompt:
    def test_includes_techniques_and_anti_patterns(self):
        system, user, techniques = build_prompt("notes", "Enzymes")
        assert "Techniques to apply" in system
        assert "re-reading the source" in system
        assert any(t.id in system for t in techniques)

    def test_notes_prompt_asks_for_sections(self):
        _, user, _ = build_prompt("notes", "Enzymes")
        assert "Why it matters" in user
        assert "Worked example" in user
        assert "Next steps" in user

    def test_flashcards_prompt_asks_for_json(self):
        _, user, _ = build_prompt("flashcards", "Enzymes", count=8)
        assert "Return JSON only" in user
        assert "8 flashcards" in user

    def test_questions_prompt_mentions_bloom_and_days(self):
        _, user, _ = build_prompt("questions", "Enzymes", count=6, days=5)
        assert "6 practice questions" in user
        assert "5 days" in user
        assert "evaluate" in user

    def test_bundle_prompt_covers_plan(self):
        _, user, _ = build_prompt("bundle", "Enzymes", days=14)
        assert "14 days" in user
        assert "Cold diagnostic" in user
        assert "If you only have two hours" in user

    def test_video_prompt_is_a_script_not_a_video(self):
        _, user, _ = build_prompt("video_script", "Enzymes", minutes=4)
        assert "4-minute" in user
        assert "script, not a rendered video" in user
        assert "On screen:" in user

    def test_context_is_included_when_given(self):
        _, user, _ = build_prompt("notes", "Enzymes", context="Chapter 4: kinetics only")
        assert "Chapter 4: kinetics only" in user
        assert "syllabus of record" in user

    def test_no_context_block_when_absent(self):
        _, user, _ = build_prompt("notes", "Enzymes")
        assert "syllabus of record" not in user

    def test_rejects_unknown_kind(self):
        with pytest.raises(ValueError, match="Unsupported"):
            build_prompt("podcast", "Enzymes")


# json parsing
class TestExtractJson:
    def test_plain_array(self):
        assert extract_json('[{"a": 1}]') == [{"a": 1}]

    def test_fenced_array(self):
        assert extract_json('```json\n[{"a": 1}]\n```') == [{"a": 1}]

    def test_prose_before_array(self):
        assert extract_json('Here are your cards:\n[{"a": 1}]') == [{"a": 1}]

    def test_object(self):
        assert extract_json('{"cards": []}') == {"cards": []}

    def test_rejects_non_json(self):
        with pytest.raises(ValueError, match="valid JSON"):
            extract_json("I cannot help with that.")


# scheduling
class TestReviewScheduling:
    def test_schedule_uses_expanding_intervals(self):
        reviews = schedule_reviews(START, len(REVIEW_INTERVALS))
        offsets = [(d - START).days for d in reviews]
        assert offsets == list(REVIEW_INTERVALS)
        assert offsets == sorted(offsets)

    def test_schedule_cycles_past_five_sessions(self):
        reviews = schedule_reviews(START, 6)
        assert (reviews[5] - START).days == REVIEW_INTERVALS[0]

    def test_zero_sessions(self):
        assert schedule_reviews(START, 0) == []


# generation
class TestGenerateNotes:
    def test_returns_markdown_body(self):
        with fake_model("# The one-sentence idea\nEnzymes speed up reactions."):
            material = generate_material("notes", "Enzymes", start_date=START)
        assert material.kind == "notes"
        assert "speed up reactions" in material.body
        assert material.cards == []
        assert len(material.next_reviews) == len(REVIEW_INTERVALS)

    def test_attaches_technique_ids(self):
        with fake_model("notes"):
            material = generate_material("notes", "Enzymes", start_date=START)
        assert material.techniques
        for tid in material.techniques:
            assert tid in TECHNIQUE_BY_ID

    def test_prompt_sent_to_model_contains_topic(self):
        with fake_model("notes") as client:
            generate_material("notes", "Enzyme kinetics", start_date=START)
        kwargs = client.messages.create.call_args.kwargs
        assert "Enzyme kinetics" in kwargs["messages"][0]["content"]
        assert "Techniques to apply" in kwargs["system"]


class TestGenerateFlashcards:
    def test_parses_cards(self):
        with fake_model(cards_json(3)):
            material = generate_material("flashcards", "Enzymes", count=3, start_date=START)
        assert len(material.cards) == 3
        assert material.cards[0].front == "Q0"
        assert material.cards[0].back == "A0"

    def test_cards_get_review_dates(self):
        with fake_model(cards_json(3)):
            material = generate_material("flashcards", "Enzymes", count=3, start_date=START)
        assert all(c.review_on for c in material.cards)
        assert all(c.review_on >= START for c in material.cards)
        assert material.next_reviews == sorted(material.next_reviews)

    def test_handles_fenced_json(self):
        with fake_model(f"```json\n{cards_json(2)}\n```"):
            material = generate_material("flashcards", "Enzymes", count=2, start_date=START)
        assert len(material.cards) == 2

    def test_handles_nested_list(self):
        with fake_model(json.dumps({"cards": json.loads(cards_json(2))})):
            material = generate_material("flashcards", "Enzymes", count=2, start_date=START)
        assert len(material.cards) == 2

    def test_skips_malformed_cards(self):
        payload = json.dumps([{"front": "Q", "back": "A"}, {"front": "", "back": "A"}, "nope"])
        with fake_model(payload):
            material = generate_material("flashcards", "Enzymes", start_date=START)
        assert len(material.cards) == 1

    def test_raises_when_no_usable_cards(self):
        with fake_model(json.dumps([{"front": "", "back": ""}])):
            with pytest.raises(ValueError, match="no usable flashcards"):
                generate_material("flashcards", "Enzymes", start_date=START)

    def test_respects_count(self):
        with fake_model(cards_json(20)):
            material = generate_material("flashcards", "Enzymes", count=4, start_date=START)
        assert len(material.cards) == 4


class TestGenerateQuestions:
    def test_parses_questions(self):
        with fake_model(questions_json()):
            material = generate_material("questions", "Enzymes", count=2, start_date=START)
        assert len(material.questions) == 2
        assert material.questions[0].bloom == "remember"

    def test_spreads_questions_across_days(self):
        with fake_model(questions_json()):
            material = generate_material("questions", "Enzymes", count=2, days=7, start_date=START)
        offsets = [(q.review_on - START).days for q in material.questions]
        assert offsets == [1, 2]

    def test_unknown_bloom_falls_back(self):
        payload = json.dumps([{"question": "Q", "answer": "A", "bloom": "transcend"}])
        with fake_model(payload):
            material = generate_material("questions", "Enzymes", days=3, start_date=START)
        assert material.questions[0].bloom in BLOOM_LEVELS
        assert material.questions[0].bloom == "understand"


class TestGenerateBundleAndVideo:
    def test_bundle_returns_body(self):
        with fake_model("## What this covers\n- Enzymes"):
            material = generate_material("bundle", "Enzymes", days=10, start_date=START)
        assert "What this covers" in material.body
        assert material.next_reviews

    def test_video_script_returns_body(self):
        with fake_model("## Cold open (15s)\nWhy do reactions need enzymes?"):
            material = generate_material("video_script", "Enzymes", minutes=3, start_date=START)
        assert "Cold open" in material.body


class TestGenerateGuardRails:
    def test_rejects_unknown_kind(self):
        with pytest.raises(ValueError, match="Unsupported"):
            generate_material("podcast", "Enzymes")

    def test_rejects_blank_topic(self):
        with pytest.raises(ValueError, match="topic"):
            generate_material("notes", "   ")

    def test_requires_api_key(self):
        client = MagicMock()
        with patch("src.llm.anthropic.Anthropic", return_value=client), \
                patch.dict(os.environ, {}, clear=True):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
                generate_material("notes", "Enzymes")

    def test_all_supported_kinds_are_generatable(self):
        assert SUPPORTED_KINDS == ("notes", "flashcards", "questions", "bundle", "video_script")


# API
class TestStudyAPI:
    @pytest.fixture(autouse=True)
    def signed_in(self, client):
        """/study/generate stores decks under a student, so sign one in."""
        response = client.post("/auth/register", json={
            "email": "student@example.com", "password": "password123",
        })
        assert response.status_code == 201
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        return client

    def test_lists_techniques(self, client):
        response = client.get("/study/techniques")
        assert response.status_code == 200
        body = response.json()
        assert len(body) == len(TECHNIQUES)
        assert body[0]["id"] == "retrieval_practice"

    def test_generate_notes(self, client):
        with fake_model("## The one-sentence idea\nEnzymes lower activation energy."):
            response = client.post("/study/generate",
                                   json={"kind": "notes", "topic": "Enzymes"})
        assert response.status_code == 200
        body = response.json()
        assert body["kind"] == "notes"
        assert "activation energy" in body["body"]
        assert body["techniques"]

    def test_generate_flashcards(self, client):
        with fake_model(cards_json(4)):
            response = client.post("/study/generate",
                                   json={"kind": "flashcards", "topic": "Enzymes", "count": 4})
        assert response.status_code == 200
        body = response.json()
        assert len(body["cards"]) == 4
        assert body["cards"][0]["review_on"]

    def test_generate_questions(self, client):
        with fake_model(questions_json()):
            response = client.post("/study/generate",
                                   json={"kind": "questions", "topic": "Enzymes", "count": 2})
        assert response.status_code == 200
        assert len(response.json()["questions"]) == 2

    def test_missing_api_key_returns_503(self, client):
        # keep the signing key: an empty environment would break the token
        env = {"SECRET_KEY": os.environ["SECRET_KEY"]}
        with patch.dict(os.environ, env, clear=True):
            response = client.post("/study/generate",
                                   json={"kind": "notes", "topic": "Enzymes"})
        assert response.status_code == 503
        assert "ANTHROPIC_API_KEY" in response.json()["detail"]

    def test_unknown_kind_returns_422(self, client):
        response = client.post("/study/generate",
                               json={"kind": "podcast", "topic": "Enzymes"})
        assert response.status_code == 422

    def test_empty_topic_returns_422(self, client):
        response = client.post("/study/generate",
                               json={"kind": "notes", "topic": "  "})
        assert response.status_code == 422

    def test_count_out_of_range_returns_422(self, client):
        response = client.post("/study/generate",
                               json={"kind": "flashcards", "topic": "Enzymes", "count": 500})
        assert response.status_code == 422

    def test_bad_model_json_returns_422(self, client):
        with fake_model("Sorry, I can't do that."):
            response = client.post("/study/generate",
                                   json={"kind": "flashcards", "topic": "Enzymes"})
        assert response.status_code == 422
