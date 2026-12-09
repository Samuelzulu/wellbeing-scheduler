from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...database.crud import (
    create_deck, delete_deck, get_deck, get_decks, get_due_cards,
    get_due_cards_for_user, record_review,
)
from ...database.models import UserORM
from ...database.session import get_db
from ...models import StudyMaterial
from ...study import generate_material, get_techniques
from ..dependencies import get_current_user
from ..schemas import (
    CardResponse,
    DeckDueResponse,
    DeckSummaryResponse,
    DueCardResponse,
    ReviewRequest,
    ReviewResponse,
    StudyDueResponse,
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


@router.get("/decks", response_model=List[DeckSummaryResponse])
def list_decks(db: Session = Depends(get_db),
               user: UserORM = Depends(get_current_user)) -> List[DeckSummaryResponse]:
    """
    Every deck you own, newest first, with its card count and how many cards are
    due today.

    A deck id only came back from /study/generate, so this is how a client finds
    its decks again after a restart.
    """
    today = date.today()
    return [
        DeckSummaryResponse(
            id=deck.id,
            topic=deck.topic,
            level=deck.level,
            created_at=deck.created_at,
            card_count=len(deck.cards),
            due_count=sum(1 for card in deck.cards if card.due_on <= today),
        )
        for deck in get_decks(db, user.id)
    ]


@router.get("/due", response_model=StudyDueResponse)
def due_everywhere(on: Optional[date] = None,
                   db: Session = Depends(get_db),
                   user: UserORM = Depends(get_current_user)) -> StudyDueResponse:
    """
    Every card due on or before `on` (default: today) in any of your decks,
    soonest first, each one tagged with the deck it belongs to.

    This answers "what should I study today?" without the client having to
    remember deck ids.
    """
    day = on or date.today()
    cards = get_due_cards_for_user(db, user.id, day)
    return StudyDueResponse(
        on=day,
        cards=[DueCardResponse.from_card(card) for card in cards],
    )


@router.delete("/decks/{deck_id}", status_code=204)
def remove(deck_id: int, db: Session = Depends(get_db),
           user: UserORM = Depends(get_current_user)) -> None:
    """Delete one of your decks with its cards and review log. Another student's
    deck answers 404."""
    if not delete_deck(db, deck_id, user.id):
        raise HTTPException(status_code=404, detail="Deck not found")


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
