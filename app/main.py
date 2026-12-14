from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.applications import router as applications_router
from app.api.config import router as config_router
from app.api.health import router as health_router
from app.api.rounds import router as rounds_router
from app.auth.firebase import init_firebase
from app.config import get_settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize Firebase Admin SDK on startup."""
    init_firebase()
    yield


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="IEEE-CS Enrollments 2027",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(applications_router)
    app.include_router(rounds_router)
    app.include_router(config_router)
    app.include_router(health_router)

    return app


app = create_app()
