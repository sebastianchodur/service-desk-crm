"""FastAPI app: JSON API under /api and the built web UI on /."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from crm.api import admin, comms, customers, tickets, work
from crm.db import Database
from crm.models import Agent
from crm.seed import seed

WEB_DIST = Path(
    os.environ.get("CRM_WEB_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist")
)


def create_app(db: Database | None = None) -> FastAPI:
    database = db or Database()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database.create_all()
        with database.sessions() as s:
            if not s.scalar(select(func.count()).select_from(Agent)):
                seed(s)
        yield

    app = FastAPI(title="Service Desk CRM", version="0.1.0", lifespan=lifespan)
    app.state.db = database
    for r in (tickets.router, comms.router, customers.router, work.router, admin.router):
        app.include_router(r)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            file = WEB_DIST / path
            if path and file.is_file() and WEB_DIST in file.resolve().parents:
                return FileResponse(file)
            return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()
