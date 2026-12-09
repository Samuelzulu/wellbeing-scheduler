from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...database.crud import (
    create_task, get_task, get_all_tasks, update_task, delete_task
)
from ...database.models import UserORM
from ..dependencies import get_current_user
from ..schemas import TaskCreate, TaskUpdate, TaskResponse

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create(payload: TaskCreate, db: Session = Depends(get_db),
           user: UserORM = Depends(get_current_user)) -> TaskResponse:
    """Create a task for the signed-in student."""
    return create_task(
        db,
        title=payload.title,
        estimated_minutes=payload.estimated_minutes,
        priority=payload.priority,
        due_date=payload.due_date,
        user_id=user.id,
        course=payload.course,
        notes=payload.notes,
    )


@router.get("/", response_model=List[TaskResponse])
def list_all(db: Session = Depends(get_db),
             user: UserORM = Depends(get_current_user)) -> List[TaskResponse]:
    """Every task of the signed-in student."""
    return get_all_tasks(db, user.id)


@router.get("/{task_id}", response_model=TaskResponse)
def retrieve(task_id: int, db: Session = Depends(get_db),
             user: UserORM = Depends(get_current_user)) -> TaskResponse:
    """One of your tasks. Another student's task answers 404."""
    task = get_task(db, task_id, user.id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.patch("/{task_id}", response_model=TaskResponse)
def update(task_id: int, payload: TaskUpdate,
           db: Session = Depends(get_db),
           user: UserORM = Depends(get_current_user)) -> TaskResponse:
    task = update_task(db, task_id, user.id, **payload.model_dump(exclude_unset=True))
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(task_id: int, db: Session = Depends(get_db),
           user: UserORM = Depends(get_current_user)) -> None:
    if not delete_task(db, task_id, user.id):
        raise HTTPException(status_code=404, detail="Task not found")
