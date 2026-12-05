import os
import secrets
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.database import create_tables
from app.routers.applicant import router as applicant_router
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.pages import router as pages_router
from app.routers.staff import router as staff_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    create_tables()
    yield


_session_secret = os.getenv("SESSION_SECRET") or secrets.token_urlsafe(32)
_https_only = os.getenv("SESSION_HTTPS_ONLY", "false").lower() in {"1", "true", "yes"}

app = FastAPI(title="Приёмная комиссия вуза", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=_session_secret,
    session_cookie="admission_session",
    max_age=8 * 60 * 60,
    same_site="lax",
    https_only=_https_only,
)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")
app.include_router(pages_router)
app.include_router(auth_router)
app.include_router(applicant_router)
app.include_router(staff_router)
app.include_router(admin_router)
