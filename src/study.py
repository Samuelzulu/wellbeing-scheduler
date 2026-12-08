"""Study assistant — turns a topic into material built on known techniques.

The mentor (V3) explains the schedule. This module (V4) produces the actual
study material: notes, flashcards, weekly questions, an exam bundle and a
video script. Every artefact is grounded in the technique knowledge base in
`techniques.py`, which is injected into the prompt, so the output uses active
recall and spacing by construction rather than by luck.

Generation needs an Anthropic key, exactly like the mentor. Tests mock the API.
"""

import json
import re
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Tuple

from .llm import complete
from .models import Flashcard, StudyMaterial, StudyQuestion
from .review import REVIEW_INTERVALS
from .techniques import (
    TECHNIQUE_BY_ID,
    TECHNIQUES,
    StudyTechnique,
    render_anti_patterns,
    render_techniques,
    select_techniques,
)

MAX_TOKENS = 4096

SUPPORTED_KINDS = ("notes", "flashcards", "questions", "bundle", "video_script")

# REVIEW_INTERVALS is imported from review.py, where the ladder is defined

BLOOM_LEVELS = ("remember", "understand", "apply", "analyse", "evaluate", "create")


# review scheduling
def schedule_reviews(start: date, sessions: int = len(REVIEW_INTERVALS)) -> List[date]:
    """Return the first `sessions` review dates after `start`."""
    return [start + timedelta(days=REVIEW_INTERVALS[i % len(REVIEW_INTERVALS)])
            for i in range(max(0, sessions))]


# prompt construction
def _system_prompt(techniques: Sequence[StudyTechnique], kind_label: str) -> str:
    return f"""You are a study-skills coach for a university student. You are producing {kind_label}.

You are not a summariser. A summary lets the student nod along and forget everything; your job is
to produce material that forces retrieval, so the output must be built on the study techniques
below.

## Techniques to apply

{render_techniques(techniques)}

## Hard rules

{render_anti_patterns()}

## Clarity rules

- Assume the student is smart but new to this topic. No assumed background.
- Short sentences. One idea per paragraph. Define every technical term the first time you use it.
- Plain words before jargon; if a term is unavoidable, define it in the same sentence.
- Prefer a concrete example over a second definition.
- No filler, no motivational padding, no "in today's fast-paced world".
- Accuracy over completeness: if something is contested or you are unsure, say so briefly.
- Mark anything the student should memorise exactly, and keep the rest conceptual.
"""


def _context_block(context: Optional[str]) -> str:
    if not context:
        return ""
    return (
        "\n\n## Source material supplied by the student\n\n"
        "Treat this as the syllabus of record. Stay inside it, and do not invent facts that "
        "contradict it.\n\n"
        f"{context.strip()}\n"
    )


def _user_prompt(
    kind: str,
    topic: str,
    context: Optional[str],
    level: str,
    count: int,
    minutes: int,
    days: int,
) -> str:
    head = (
        f"Topic: {topic}\n"
        f"Student level: {level}\n"
        f"Plan horizon: {days} days"
    )

    if kind == "notes":
        body = f"""Write study notes as Markdown with exactly these sections:

## The one-sentence idea
The whole topic in one sentence a beginner understands.

## Why it matters
Two or three sentences: where this shows up in exams or real problems.

## Core concepts as questions
A numbered list of {max(4, count // 2)} items. Each item is a question a student must be able to
answer from memory, followed by the answer on the next line in italics, prefixed with "Check:".
No concept may appear only as prose.

## Worked example
One concrete example, reasoned step by step, with the reasoning annotated.

## Where students go wrong
Three specific misconceptions, each with the correction in one sentence.

## Self-test
Three questions with answers hidden under "Check:" lines.

## Next steps
A retrieval schedule: what to review on day 1, day 3, day 7 and day 16, each in one line."""
    elif kind == "flashcards":
        body = f"""Write {count} flashcards for spaced repetition.

Rules for each card:
- One fact, definition, distinction or small step per card. Never two.
- The front is a question or a prompt that cannot be answered by yes/no.
- The back is the shortest complete answer, one to three sentences.
- Cards must be answerable without seeing the others; no "as above".

Return JSON only, no prose and no code fence:

[{{"front": "...", "back": "...", "technique": "<technique id>", "difficulty": "easy|medium|hard"}}]

Valid technique ids: {", ".join(TECHNIQUE_BY_ID)}."""
    elif kind == "questions":
        body = f"""Write {count} practice questions spread across {days} days of the week, moving up
the Bloom ladder: early days are remember and understand, middle days are apply and analyse, the
last days are evaluate and create. At least one question must combine two topics (interleaving).

Each answer must be a mark-scheme style model answer of two to four sentences: what earns the
marks, not just the conclusion.

Return JSON only, no prose and no code fence:

[{{"question": "...", "answer": "...", "bloom": "{'|'.join(BLOOM_LEVELS)}", "technique": "<id>"}}]

Valid technique ids: {", ".join(TECHNIQUE_BY_ID)}."""
    elif kind == "bundle":
        body = f"""Write an exam study bundle for the next {days} days as Markdown:

## What this covers
The scope in three bullets, plus what is explicitly out of scope.

## Cold diagnostic (do this first)
Three questions to attempt before studying anything, answers held back under "Check:" lines.

## Day-by-day plan
A table with columns: Day, Session, Minutes, Technique, What you produce. Every day has one
retrieval task and one new-learning task, and no new learning after the evening cutoff.

## The keep-list
The 8-12 items that must be automatic for the exam: definitions, formulas or distinctions, each
with a one-line cue.

## Two mock questions
One easy, one hard, each with a model answer and where marks are lost.

## If you only have two hours
The highest-yield 120 minutes, in order."""
    else:  # video_script
        body = f"""Write a production-ready script for a {minutes}-minute explainer video as Markdown.

The JSON output is a script, not a rendered video: write it so a person (or a slide tool) could
shoot or animate it without asking follow-up questions.

Structure:
## Cold open (15s)
A question the viewer cannot answer yet.

## Scene by scene
For each scene: **Scene title**, `On screen:` (slide text or diagram description),
`Narration:` (what is spoken, written for the ear, short sentences), and `Cue:` (when to cut or
when an on-screen prompt appears).

## Retrieval pause
A spoken prompt that asks the viewer to pause and recall, then the answer revealed on screen.

## Recap
Three takeaways, each under 12 words.

## Production notes
What to draw, what not to draw, and the one thing to get right."""
    return f"{head}\n\n{body}{_context_block(context)}"


# output parsing
_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n?|\n?```\s*$", re.MULTILINE)


def extract_json(text: str):
    """Pull the JSON array or object out of a model reply.

    Models wrap JSON in code fences or add a sentence first. Both are common, so
    both are handled rather than trusted against.
    """
    cleaned = _FENCE.sub("", text.strip()).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    for opener, closer in (("[", "]"), ("{", "}")):
        start, end = cleaned.find(opener), cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("The model did not return valid JSON.")


def _json_items(raw: str, expected: str) -> List[dict]:
    """Parse the reply into the JSON list of items it was asked for.

    Models wrap JSON in fences and sometimes nest the list under a key, so both
    are handled rather than trusted against.
    """
    data = extract_json(raw)
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                data = value
                break
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list of {expected}.")
    return data


def _string_field(item: dict, *names: str) -> str:
    for name in names:
        value = item.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _parse_cards(raw: str, start: date, limit: int) -> List[Flashcard]:
    """Turn the reply into validated cards with review dates attached."""
    data = _json_items(raw, "flashcards")
    reviews = schedule_reviews(start, max(1, len(data)))
    cards: List[Flashcard] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        front = _string_field(item, "front", "question")
        back = _string_field(item, "back", "answer")
        if not front or not back:
            continue
        cards.append(Flashcard(
            front=front,
            back=back,
            technique=_string_field(item, "technique") or "retrieval_practice",
            difficulty=(_string_field(item, "difficulty") or "medium").lower(),
            review_on=reviews[min(index, len(reviews) - 1)],
        ))
        if len(cards) >= limit:
            break

    if not cards:
        raise ValueError("The model returned no usable flashcards.")
    return cards


def _parse_questions(raw: str, start: date, days: int, limit: int) -> List[StudyQuestion]:
    """Turn the reply into validated questions, one practice day each."""
    data = _json_items(raw, "questions")
    span = max(1, days)
    questions: List[StudyQuestion] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        question = _string_field(item, "question")
        answer = _string_field(item, "answer")
        if not question or not answer:
            continue
        bloom = (_string_field(item, "bloom") or "understand").lower()
        if bloom not in BLOOM_LEVELS:
            bloom = "understand"
        questions.append(StudyQuestion(
            question=question,
            answer=answer,
            bloom=bloom,
            technique=_string_field(item, "technique") or "retrieval_practice",
            review_on=start + timedelta(days=(index % span) + 1),
        ))
        if len(questions) >= limit:
            break

    if not questions:
        raise ValueError("The model returned no usable questions.")
    return questions


# public interface
def build_prompt(
    kind: str,
    topic: str,
    context: Optional[str] = None,
    level: str = "university undergraduate",
    count: int = 12,
    minutes: int = 5,
    days: int = 7,
) -> Tuple[str, str, List[StudyTechnique]]:
    """Build (system, user, techniques) for one artefact. Pure, so it is testable."""
    if kind not in SUPPORTED_KINDS:
        raise ValueError(
            f"Unsupported study material kind '{kind}'. "
            f"Choose one of: {', '.join(SUPPORTED_KINDS)}"
        )
    techniques = select_techniques(f"{topic} {context or ''}", limit=4)
    system = _system_prompt(techniques, kind.replace("_", " "))
    user = _user_prompt(kind, topic, context, level, count, minutes, days)
    return system, user, techniques


def generate_material(
    kind: str,
    topic: str,
    context: Optional[str] = None,
    level: str = "university undergraduate",
    count: int = 12,
    minutes: int = 5,
    days: int = 7,
    start_date: Optional[date] = None,
) -> StudyMaterial:
    """Generate one study artefact, grounded in the technique knowledge base.

    `start_date` defaults to today and anchors every review date, so callers
    (and tests) can generate a pack for a specific week.
    """
    if not topic or not topic.strip():
        raise ValueError("topic must not be empty")

    start = start_date or date.today()
    system, user, techniques = build_prompt(
        kind=kind, topic=topic, context=context,
        level=level, count=count, minutes=minutes, days=days,
    )

    raw = complete(system, [{"role": "user", "content": user}], MAX_TOKENS)

    material = StudyMaterial(
        kind=kind,
        topic=topic.strip(),
        context=context,
        level=level,
        techniques=[t.id for t in techniques],
        generated_on=start,
    )

    if kind == "flashcards":
        material.cards = _parse_cards(raw, start, limit=max(1, count))
    elif kind == "questions":
        material.questions = _parse_questions(raw, start, days=max(1, days), limit=max(1, count))
    else:
        material.body = raw.strip()

    # prose artefacts carry no per-item dates, so they get the generic schedule
    scheduled = material.cards + material.questions
    material.next_reviews = (
        sorted({item.review_on for item in scheduled if item.review_on})
        if scheduled else schedule_reviews(start, len(REVIEW_INTERVALS))
    )
    return material


def print_study_material(material: StudyMaterial) -> None:
    """Print generated material for the CLI."""
    names = [TECHNIQUE_BY_ID[t].name if t in TECHNIQUE_BY_ID else t for t in material.techniques]
    print(f"\n==================== STUDY {material.kind.upper()} ====================")
    print(f"Topic: {material.topic}")
    print(f"Techniques: {', '.join(names)}\n")

    if material.body:
        print(material.body)

    for card in material.cards:
        when = card.review_on.isoformat() if card.review_on else "unscheduled"
        print(f"\n[{card.difficulty}/{when}] {card.front}")
        print(f"  -> {card.back}")

    for question in material.questions:
        when = question.review_on.isoformat() if question.review_on else "unscheduled"
        print(f"\n[{question.bloom}/{when}] {question.question}")
        print(f"  -> {question.answer}")

    if material.next_reviews:
        dates = ", ".join(d.isoformat() for d in material.next_reviews)
        print(f"\nReview on: {dates}\n")


def get_techniques() -> List[Dict[str, object]]:
    """The knowledge base as plain dicts, for the API and CLI."""
    return [
        {
            "id": t.id,
            "name": t.name,
            "evidence": t.evidence,
            "citation": t.citation,
            "summary": t.summary,
            "best_for": list(t.tags),
        }
        for t in TECHNIQUES
    ]
