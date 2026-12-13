"""FastAPI app: JSON API under /api and the built web UI on /."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from crm import hours, mail, webhooks
from crm.api import (
    admin,
    coaching,
    comms,
    core,
    customers,
    finance,
    hiring,
    integrations,
    learning,
    portal,
    tickets,
    voice,
    work,
)
from crm.db import Database
from crm.models import Agent
from crm.seed import seed

WEB_DIST = Path(
    os.environ.get("CRM_WEB_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist")
)


log = logging.getLogger("crm")


def create_app(db: Database | None = None, background: bool = True) -> FastAPI:
    """`background=False` turns off the webhook sender loop (tests drive it by hand)."""
    database = db or Database()

    def send_due() -> None:
        with database.sessions() as s:
            webhooks.dispatch_due(s)
            mail.tick(s)

    async def sender_loop() -> None:
        while True:
            try:
                await asyncio.to_thread(send_due)
            except Exception:  # keep the loop alive; the next round tries again
                log.exception("webhook sender failed")
            await asyncio.sleep(3)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if database.schema_outdated():
            # A demo database from an older version: rebuild it from the seed.
            database.drop_all()
        database.create_all()
        with database.sessions() as s:
            if not s.scalar(select(func.count()).select_from(Agent)):
                seed(s)
            hours.load(s)
        task = asyncio.create_task(sender_loop()) if background else None
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Service Desk CRM", version="0.1.0", lifespan=lifespan)
    app.state.db = database

    @app.middleware("http")
    async def remember_client(request: Request, call_next: Any) -> Any:
        token = core.CLIENT.set(request.headers.get("x-client", "")[:20])
        try:
            return await call_next(request)
        finally:
            core.CLIENT.reset(token)

    for r in (
        tickets.router,
        comms.router,
        customers.router,
        work.router,
        admin.router,
        integrations.router,
        coaching.router,
        hiring.router,
        learning.router,
        voice.router,
        portal.router,
        portal.staff,
        finance.router,
    ):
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
            if path.split("/")[0] == "portal" and (WEB_DIST / "portal.html").exists():
                return FileResponse(WEB_DIST / "portal.html")  # the customers' own app
            return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()
