from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from ..auth import secret_key
from ..database.session import init_db
from .routers import tasks, events, plans, mentor, auth, imports, study

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    # fail here, not on the first login, when the signing key is missing
    secret_key()

    app = FastAPI(
        title="Student Well-Being Scheduler",
        description="Generate and persist balanced weekly schedules.",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.include_router(auth.router)
    app.include_router(imports.router)
    app.include_router(tasks.router)
    app.include_router(events.router)
    app.include_router(plans.router)
    app.include_router(mentor.router)
    app.include_router(study.router)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def study_page() -> FileResponse:
        """The one-page study UI: sign in, my decks, what is due today, grade a card."""
        return FileResponse(Path(__file__).parent / "static" / "study.html")

    return app


app = create_app()