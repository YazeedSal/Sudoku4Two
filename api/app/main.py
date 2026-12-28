import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app import cleanup, site
from app.config import settings
from app.db import engine, get_session
from app.errors import install_error_handlers
from app.game.routes import router as game_router
from app.guard import BodyLimitMiddleware, ClientAddressMiddleware, SecurityHeadersMiddleware
from app.identity.mail import get_mailer
from app.identity.routes import router as identity_router
from app.live.routes import router as room_router
from app.live.service import live
from app.live.socket import router as live_router
from app.notifications import dispatch as notifications
from app.notifications.routes import router as notification_router
from app.origin import OriginCheckMiddleware
from app.push.routes import router as push_router
from app.push.webpush import WebPushChannel
from app.social.routes import router as social_router
from app.tournaments import worker as tournament_worker
from app.tournaments.routes import router as tournament_router
from app.xp.routes import router as xp_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if settings.app_env != "development" and get_mailer() is None:
        logging.getLogger(__name__).warning(
            "RESEND_API_KEY is not set: password reset emails cannot be sent."
        )
    tasks = [
        asyncio.create_task(live.run()),
        asyncio.create_task(tournament_worker.run()),
        asyncio.create_task(notifications.run()),
        asyncio.create_task(cleanup.run()),
    ]
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await notifications.dispatcher.close()
    await engine.dispose()


# How notifications reach people. A phone app will add its own channel here.
notifications.dispatcher.channels = [WebPushChannel()]

app = FastAPI(title="Sudoku4Two API", lifespan=lifespan)
install_error_handlers(app)
# The last added sees a request first.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(OriginCheckMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
if settings.web_dir is not None:
    app.add_middleware(site.SiteMiddleware, files=site.load(settings.web_dir))
app.add_middleware(ClientAddressMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(identity_router)
app.include_router(game_router)
app.include_router(xp_router)
app.include_router(room_router)
app.include_router(social_router)
app.include_router(live_router)
app.include_router(tournament_router)
app.include_router(notification_router)
app.include_router(push_router)


class Health(BaseModel):
    status: Literal["ok"]


@app.get("/api/health")
async def health(session: Annotated[AsyncSession, Depends(get_session)]) -> Health:
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        raise HTTPException(503, "Database unavailable") from error
    return Health(status="ok")
