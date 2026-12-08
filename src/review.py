"""Spaced-repetition review scheduling.

Free of the LLM and the database, so the API, the CRUD layer and the tests
share one definition of how a grade moves a card along its review ladder.

`REVIEW_INTERVALS` is the rung a card climbs when a review goes well. Ease then
stretches or shrinks the interval: a student who keeps answering "easy" waits
longer than one who keeps answering "hard". A grade of "again" drops the card
back to tomorrow and costs ease, which is the honest response to a forgotten
card rather than a polite nudge forward.
"""

from datetime import date, timedelta
from typing import List, Sequence, Tuple

# expanding review intervals, in days — one rung of the ladder each
REVIEW_INTERVALS = (1, 3, 7, 16, 35)

GRADES = ("again", "hard", "good", "easy")

DEFAULT_EASE = 2.5
MIN_EASE = 1.3
MAX_EASE = 2.8

# how far one grade moves ease; "good" is the neutral answer
EASE_SHIFT = {"again": -0.2, "hard": -0.15, "good": 0.0, "easy": 0.15}

TOP_STEP = len(REVIEW_INTERVALS) - 1


def steps_for_dates(due_dates: Sequence[date]) -> List[int]:
    """The ladder rung for each review date in a freshly generated deck.

    The generator spreads a deck across the ladder from the day its schedule
    starts, which is a week away for a deck planned for later. Measuring from
    the earliest date rather than from today keeps every card on the rung it
    was given, so a card's stored state and its due date agree. """
    dates = list(due_dates)
    if not dates:
        return []
    anchor = min(dates) - timedelta(days=REVIEW_INTERVALS[0])
    return [min(range(TOP_STEP + 1),
                key=lambda step: abs(REVIEW_INTERVALS[step] - (due - anchor).days))
            for due in dates]


def next_schedule(step: int, ease: float, grade: str) -> Tuple[int, int, float]:
    """Return (interval_days, new_step, new_ease) for one graded review.

    "again" forgets the rung and comes back tomorrow; "hard" stays on the rung
    it was on; "good" and "easy" climb one. The ladder tops out at 35 days,
    which maximum ease stretches to about 39.
    """
    if grade not in GRADES:
        raise ValueError(f"Unknown grade '{grade}'. Choose one of: {', '.join(GRADES)}")

    step = max(0, min(TOP_STEP, step))
    new_ease = round(min(MAX_EASE, max(MIN_EASE, ease + EASE_SHIFT[grade])), 2)

    if grade == "again":
        return REVIEW_INTERVALS[0], 0, new_ease

    new_step = min(TOP_STEP, step + (0 if grade == "hard" else 1))
    days = max(1, round(REVIEW_INTERVALS[new_step] * new_ease / DEFAULT_EASE))
    return days, new_step, new_ease
