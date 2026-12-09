from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from .models import (
    TaskORM, EventORM, WellnessGoalORM, PreferencesORM, PlanORM, PlanBlockORM,
    StudyCardORM, StudyDeckORM, StudyReviewORM,
)
from ..review import DEFAULT_EASE, next_schedule, steps_for_dates


# Tasks

def create_task(db: Session, title: str, estimated_minutes: int, priority: int,
                due_date: date, user_id: int, course: Optional[str] = None,
                notes: Optional[str] = None) -> TaskORM:
    task = TaskORM(
        title=title,
        estimated_minutes=estimated_minutes,
        priority=priority,
        due_date=due_date,
        user_id=user_id,
        course=course,
        notes=notes,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_task(db: Session, task_id: int, user_id: int) -> Optional[TaskORM]:
    """One task owned by `user_id`, or None. Another student's task looks like
    a task that does not exist, so its existence does not leak."""
    return (
        db.query(TaskORM)
        .filter(TaskORM.id == task_id, TaskORM.user_id == user_id)
        .first()
    )


def get_all_tasks(db: Session, user_id: int) -> List[TaskORM]:
    return db.query(TaskORM).filter(TaskORM.user_id == user_id).all()


def update_task(db: Session, task_id: int, user_id: int, **kwargs) -> Optional[TaskORM]:
    task = get_task(db, task_id, user_id)
    if not task:
        return None
    for key, value in kwargs.items():
        if hasattr(task, key) and value is not None:
            setattr(task, key, value)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task_id: int, user_id: int) -> bool:
    task = get_task(db, task_id, user_id)
    if not task:
        return False
    db.delete(task)
    db.commit()
    return True


# Events

def create_event(db: Session, name: str, date: date, start_time, end_time,
                 user_id: int, category: Optional[str] = None) -> EventORM:
    event = EventORM(
        name=name,
        date=date,
        start_time=start_time,
        end_time=end_time,
        user_id=user_id,
        category=category,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def get_event(db: Session, event_id: int, user_id: int) -> Optional[EventORM]:
    """One event owned by `user_id`, or None."""
    return (
        db.query(EventORM)
        .filter(EventORM.id == event_id, EventORM.user_id == user_id)
        .first()
    )


def get_all_events(db: Session, user_id: int) -> List[EventORM]:
    return db.query(EventORM).filter(EventORM.user_id == user_id).all()


def delete_event(db: Session, event_id: int, user_id: int) -> bool:
    event = get_event(db, event_id, user_id)
    if not event:
        return False
    db.delete(event)
    db.commit()
    return True


# WellnessGoal

def create_wellness_goal(db: Session, min_sleep_hours_per_day: float, workouts_per_week: int, meals_per_day: int,self_care_blocks_per_week: int) -> WellnessGoalORM:
    goal = WellnessGoalORM(
        min_sleep_hours_per_day=min_sleep_hours_per_day,
        workouts_per_week=workouts_per_week,
        meals_per_day=meals_per_day,
        self_care_blocks_per_week=self_care_blocks_per_week,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def get_latest_wellness_goal(db: Session) -> Optional[WellnessGoalORM]:
    return db.query(WellnessGoalORM).order_by(WellnessGoalORM.id.desc()).first()


# Preferences

def create_preferences(db: Session, earliest_start, latest_end, study_block_minutes: int, break_minutes: int) -> PreferencesORM:
    prefs = PreferencesORM(
        earliest_start=earliest_start,
        latest_end=latest_end,
        study_block_minutes=study_block_minutes,
        break_minutes=break_minutes,
    )
    db.add(prefs)
    db.commit()
    db.refresh(prefs)
    return prefs


def get_latest_preferences(db: Session) -> Optional[PreferencesORM]:
    return db.query(PreferencesORM).order_by(PreferencesORM.id.desc()).first()


# Plans

def create_plan(db: Session, week_start: date, weekly_balance_score: Optional[float],
                blocks: List[dict], user_id: int) -> PlanORM:
    """
    Persist a generated plan for the student who owns it. `blocks` is the list of
    block dicts from the engine, each with keys: day, start, end, category.
    """
    plan = PlanORM(
        created_at=date.today(),
        week_start=week_start,
        weekly_balance_score=weekly_balance_score,
        user_id=user_id,
    )
    db.add(plan)
    db.flush()  # get plan.id before adding blocks

    for block in blocks:
        db.add(PlanBlockORM(
            plan_id=plan.id,
            day=block["day"],
            start_time=block["start"],
            end_time=block["end"],
            category=block["category"],
        ))

    db.commit()
    db.refresh(plan)
    return plan


def get_plan(db: Session, plan_id: int, user_id: int) -> Optional[PlanORM]:
    """One plan owned by `user_id`, or None."""
    return (
        db.query(PlanORM)
        .filter(PlanORM.id == plan_id, PlanORM.user_id == user_id)
        .first()
    )


def get_all_plans(db: Session, user_id: int) -> List[PlanORM]:
    return (
        db.query(PlanORM)
        .filter(PlanORM.user_id == user_id)
        .order_by(PlanORM.created_at.desc())
        .all()
    )

# Users
def create_user(db: Session, email: str, hashed_password: str) -> "UserORM":
    from .models import UserORM
    user = UserORM(
        email=email,
        hashed_password=hashed_password,
        created_at=date.today(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_user_by_email(db: Session, email: str) -> Optional["UserORM"]:
    from .models import UserORM
    return db.query(UserORM).filter(UserORM.email == email).first()


def get_user_by_id(db: Session, user_id: int) -> Optional["UserORM"]:
    from .models import UserORM
    return db.query(UserORM).filter(UserORM.id == user_id).first()


# Study decks and reviews
def create_deck(db: Session, topic: str, cards: List, user_id: int,
                level: Optional[str] = None) -> Tuple[StudyDeckORM, List[StudyCardORM]]:
    """
    Persist a generated flashcard deck for the student who owns it. `cards` are
    Pydantic Flashcards that already carry a review date.

    Returns the deck and its card rows in the same order as `cards`, so the
    caller can attach the new ids to the response it is about to send.
    """
    created_on = date.today()
    deck = StudyDeckORM(topic=topic, level=level, created_at=created_on,
                        user_id=user_id)
    db.add(deck)
    db.flush()  # get deck.id before adding cards

    due_dates = [card.review_on or created_on for card in cards]
    steps = steps_for_dates(due_dates)

    rows = []
    for card, due_on, step in zip(cards, due_dates, steps):
        rows.append(StudyCardORM(
            deck_id=deck.id,
            front=card.front,
            back=card.back,
            technique=card.technique,
            difficulty=card.difficulty,
            due_on=due_on,
            # the rung the generator gave the card, so a good review moves on
            # from there instead of jumping back down the ladder
            interval_step=step,
            ease=DEFAULT_EASE,
        ))
    db.add_all(rows)
    db.commit()
    db.refresh(deck)
    return deck, rows


def get_deck(db: Session, deck_id: int, user_id: int) -> Optional[StudyDeckORM]:
    """One deck owned by `user_id`, or None. Another student's deck looks the
    same as a deck that does not exist, so its existence does not leak."""
    return (
        db.query(StudyDeckORM)
        .filter(StudyDeckORM.id == deck_id, StudyDeckORM.user_id == user_id)
        .first()
    )


def get_decks(db: Session, user_id: int) -> List[StudyDeckORM]:
    """Every deck of one student, newest first."""
    return (
        db.query(StudyDeckORM)
        .filter(StudyDeckORM.user_id == user_id)
        .order_by(StudyDeckORM.created_at.desc(), StudyDeckORM.id.desc())
        .all()
    )


def get_due_cards_for_user(db: Session, user_id: int, on: date) -> List[StudyCardORM]:
    """Cards due on or before `on` in any deck the student owns, soonest first."""
    return (
        db.query(StudyCardORM)
        .join(StudyDeckORM)
        .filter(StudyDeckORM.user_id == user_id, StudyCardORM.due_on <= on)
        .order_by(StudyCardORM.due_on, StudyCardORM.deck_id, StudyCardORM.id)
        .all()
    )


def delete_deck(db: Session, deck_id: int, user_id: int) -> bool:
    """Remove a deck with its cards and their review log. False when it is not
    the student's deck or does not exist."""
    deck = get_deck(db, deck_id, user_id)
    if not deck:
        return False
    db.delete(deck)
    db.commit()
    return True


def get_due_cards(db: Session, deck_id: int, on: date) -> List[StudyCardORM]:
    """Cards in a deck due on or before `on`, soonest first."""
    return (
        db.query(StudyCardORM)
        .filter(StudyCardORM.deck_id == deck_id, StudyCardORM.due_on <= on)
        .order_by(StudyCardORM.due_on, StudyCardORM.id)
        .all()
    )


def record_review(db: Session, card_id: int, grade: str, session_minutes: int,
                  user_id: int) -> Optional[Tuple[StudyCardORM, StudyReviewORM]]:
    """
    Grade a card: reschedule it and append the outcome to the review log.

    Returns (card, review), or None when the card does not exist or its deck
    belongs to another student. The log row keeps the technique and the session
    length as they were at the time, which is the data a personalised study
    plan would learn from.
    """
    card = (
        db.query(StudyCardORM)
        .join(StudyDeckORM)
        .filter(StudyCardORM.id == card_id, StudyDeckORM.user_id == user_id)
        .first()
    )
    if not card:
        return None

    days, step, ease = next_schedule(card.interval_step, card.ease, grade)
    card.interval_step = step
    card.ease = ease
    card.due_on = date.today() + timedelta(days=days)

    review = StudyReviewORM(
        card_id=card.id,
        technique=card.technique,
        grade=grade,
        session_minutes=session_minutes,
        interval_days=days,
        ease=ease,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(review)
    db.commit()
    db.refresh(card)
    db.refresh(review)
    return card, review