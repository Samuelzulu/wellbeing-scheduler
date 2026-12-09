import csv
import io
import json
from datetime import date
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ...database.session import get_db
from ...database.crud import create_task, create_event
from ...models import Task as TaskPydantic, Event as EventPydantic
from ..dependencies import get_current_user
from ..schemas import TaskResponse, EventResponse

router = APIRouter(prefix="/import", tags=["import"])


# helpers

# def _parse_date(value: str) -> date:
#     for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
#         try:
#             return date.fromisoformat(value) if fmt == "%Y-%m-%d" else \
#                    date(*[int(x) for x in value.split("/")] [::-1 if fmt == "%d/%m/%Y" else 1: ])
#         except ValueError:
#             continue
#     raise ValueError(f"Unrecognised date format: {value!r}. Use YYYY-MM-DD.")


def _parse_date_safe(value: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"Invalid date: {value!r}. Use YYYY-MM-DD.")


def _validate_task_row(row: dict, index: int) -> tuple[dict | None, str | None]:
    """Validate a single task row. Returns (clean_data, error_string)."""
    try:
        title = row.get("title", "").strip()
        if not title:
            return None, f"Row {index}: 'title' is required"

        estimated_minutes = int(row.get("estimated_minutes", 0))
        priority = int(row.get("priority", 0))
        due_date_str = row.get("due_date", "").strip()

        if estimated_minutes <= 0:
            return None, f"Row {index}: 'estimated_minutes' must be > 0"
        if not 1 <= priority <= 5:
            return None, f"Row {index}: 'priority' must be between 1 and 5"
        if not due_date_str:
            return None, f"Row {index}: 'due_date' is required"

        due_date = _parse_date_safe(due_date_str)
        if due_date < date.today():
            return None, f"Row {index}: 'due_date' cannot be in the past"

        return {
            "title": title,
            "estimated_minutes": estimated_minutes,
            "priority": priority,
            "due_date": due_date,
            "course": row.get("course", "").strip() or None,
            "notes": row.get("notes", "").strip() or None,
        }, None

    except (ValueError, TypeError) as e:
        return None, f"Row {index}: {e}"


def _validate_event_row(row: dict, index: int) -> tuple[dict | None, str | None]:
    """Validate a single event row. Returns (clean_data, error_string)."""
    try:
        from datetime import time as dtime
        name = row.get("name", "").strip()
        if not name:
            return None, f"Row {index}: 'name' is required"

        date_str = row.get("date", "").strip()
        start_str = row.get("start_time", "").strip()
        end_str = row.get("end_time", "").strip()

        if not date_str:
            return None, f"Row {index}: 'date' is required"
        if not start_str:
            return None, f"Row {index}: 'start_time' is required"
        if not end_str:
            return None, f"Row {index}: 'end_time' is required"

        event_date = _parse_date_safe(date_str)
        start_time = dtime.fromisoformat(start_str)
        end_time = dtime.fromisoformat(end_str)

        if end_time <= start_time:
            return None, f"Row {index}: 'end_time' must be after 'start_time'"

        return {
            "name": name,
            "date": event_date,
            "start_time": start_time,
            "end_time": end_time,
            "category": row.get("category", "").strip() or None,
        }, None

    except (ValueError, TypeError) as e:
        return None, f"Row {index}: {e}"


def _read_rows(content: bytes, filename: str) -> List[dict]:
    """Parse uploaded file into a list of row dicts (JSON or CSV)."""
    text = content.decode("utf-8-sig")  # handle BOM from Excel CSVs

    if filename.endswith(".json"):
        data = json.loads(text)
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            raise ValueError("JSON must be an array of objects or a single object")
        return data

    elif filename.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        return [row for row in reader]

    else:
        raise ValueError("Only .json and .csv files are supported")


# endpoints

@router.post("/tasks", status_code=status.HTTP_200_OK)
def import_tasks(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> dict:
    """
    Upload a JSON or CSV file to bulk-create tasks.
    Returns a report of created tasks and any validation errors.

    CSV columns: title, estimated_minutes, priority, due_date, course (opt), notes (opt)
    JSON: array of objects with the same keys.
    """
    content = file.file.read()
    filename = (file.filename or "").lower()

    try:
        rows = _read_rows(content, filename)
    except (ValueError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    created = []
    errors = []

    for i, row in enumerate(rows, start=1):
        clean, error = _validate_task_row(row, i)
        if error:
            errors.append(error)
            continue
        task = create_task(
            db,
            title=clean["title"],
            estimated_minutes=clean["estimated_minutes"],
            priority=clean["priority"],
            due_date=clean["due_date"],
            user_id=current_user.id,
            course=clean["course"],
            notes=clean["notes"],
        )
        created.append({"id": task.id, "title": task.title})

    return {
        "created": len(created),
        "errors": len(errors),
        "tasks": created,
        "error_details": errors,
    }


@router.post("/events", status_code=status.HTTP_200_OK)
def import_events(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> dict:
    """
    Upload a JSON or CSV file to bulk-create events.
    Returns a report of created events and any validation errors.

    CSV columns: name, date, start_time, end_time, category (opt)
    JSON: array of objects with the same keys.
    """
    content = file.file.read()
    filename = (file.filename or "").lower()

    try:
        rows = _read_rows(content, filename)
    except (ValueError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    created = []
    errors = []

    for i, row in enumerate(rows, start=1):
        clean, error = _validate_event_row(row, i)
        if error:
            errors.append(error)
            continue
        event = create_event(
            db,
            name=clean["name"],
            date=clean["date"],
            start_time=clean["start_time"],
            end_time=clean["end_time"],
            user_id=current_user.id,
            category=clean["category"],
        )
        created.append({"id": event.id, "name": event.name})

    return {
        "created": len(created),
        "errors": len(errors),
        "events": created,
        "error_details": errors,
    }