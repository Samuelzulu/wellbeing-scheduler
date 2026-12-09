from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...database.crud import create_deck, get_deck, get_due_cards, record_review
from ...database.models import UserORM
from ...database.session import get_db
from ...models import StudyMaterial
from ...study import generate_material, get_techniques
from ..dependencies import get_current_user
from ..schemas import (
    CardResponse,
    DeckDueResponse,
    ReviewRequest,
    ReviewResponse,
    StudyRequest,
    TechniqueInfo,
)

router = APIRouter(prefix="/study", tags=["study"])


@router.get("/techniques", response_model=List[TechniqueInfo])
def list_techniques() -> List[TechniqueInfo]:
    """The study-technique knowledge base the generator grounds every artifact in."""
    return [TechniqueInfo(**item) for item in get_techniques()]


@router.post("/generate", response_model=StudyMaterial)
def generate(payload: StudyRequest, db: Session = Depends(get_db),
             user: UserORM = Depends(get_current_user)) -> StudyMaterial:
    """
    Generate study material for a topic.

    Kinds: notes, flashcards, questions, bundle, video_script.
    Returns Markdown for prose artifacts and structured cards/questions for
    the rest, with spaced review dates attached.

    A flashcard deck is stored under the signed-in student, and the response
    carries the deck id and a card id for every card, so the review loop can
    address them afterwards.
    """
    try:
        material = generate_material(
            kind=payload.kind,
            topic=payload.topic,
            context=payload.context,
            level=payload.level,
            count=payload.count,
            minutes=payload.minutes,
            days=payload.days,
            start_date=payload.start_date,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    if material.cards:
        deck, rows = create_deck(
            db, topic=material.topic, cards=material.cards, user_id=user.id,
            level=material.level,
        )
        material.deck_id = deck.id
        for card, row in zip(material.cards, rows):
            card.id = row.id

    return material


@router.get("/decks/{deck_id}/due", response_model=DeckDueResponse)
def due(deck_id: int, on: Optional[date] = None,
        db: Session = Depends(get_db),
        user: UserORM = Depends(get_current_user)) -> DeckDueResponse:
    """
    The cards of a deck due on or before `on` (default: today), soonest first.

    Reviewing is only possible if the client can ask what is due, so this is
    the read half of the review loop. Only the deck's owner sees it; anyone
    else gets a 404, which does not reveal that the deck exists.
    """
    deck = get_deck(db, deck_id, user.id)
    if not deck:
        raise HTTPException(status_code=404, detail="Deck not found")

    day = on or date.today()
    cards = get_due_cards(db, deck_id, day)
    return DeckDueResponse(
        deck_id=deck.id,
        topic=deck.topic,
        on=day,
        cards=[CardResponse.model_validate(card) for card in cards],
    )


@router.post("/review", response_model=ReviewResponse)
def review(payload: ReviewRequest, db: Session = Depends(get_db),
           user: UserORM = Depends(get_current_user)) -> ReviewResponse:
    """
    Grade one card: again, hard, good or easy.

    The card is rescheduled and the outcome (technique, session length, grade,
    resulting interval) is logged, which is the data a personalised study plan
    would be trained on. A card in someone else's deck is a 404, the same as
    one that does not exist.
    """
    result = record_review(
        db,
        card_id=payload.card_id,
        grade=payload.grade,
        session_minutes=payload.session_minutes,
        user_id=user.id,
    )
    if not result:
        raise HTTPException(status_code=404, detail="Card not found")

    card, entry = result
    return ReviewResponse(
        card_id=card.id,
        deck_id=card.deck_id,
        grade=entry.grade,
        technique=entry.technique,
        session_minutes=entry.session_minutes,
        interval_days=entry.interval_days,
        ease=entry.ease,
        due_on=card.due_on,
        reviewed_at=entry.reviewed_at,
    )
