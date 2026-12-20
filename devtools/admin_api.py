"""Run the existing admin routes locally without importing applicant routes.

From the repository root, run:
    python -m uvicorn devtools.admin_api:app --env-file .env --reload --port 8000

Uses the configured Firebase project and DynamoDB table, including real writes.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin_counts, admin_domains, admin_questions, admin_results, admin_rounds, auth, config
from app.auth.firebase import init_firebase
from app.config import get_settings
from app.db.repository import ConfigRepository
from app.dependencies import get_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_firebase()
    # Follow app.main's startup policy: use environment defaults if flags are absent.
    try:
        flags = ConfigRepository(get_database()).get_app_flags()
    except Exception:
        logging.getLogger(__name__).warning("Could not load APP_FLAGS. Using local settings.")
        flags = None
    if flags is not None:
        settings = get_settings()
        settings.current_cycle = flags.current_cycle
        settings.published_rounds = flags.published_rounds
        settings.quiz_grace_seconds = flags.quiz_grace_seconds
        settings.enrollment_open = flags.enrollment_open
        settings.domain_selection_enabled = flags.domain_selection_enabled
    yield


app = FastAPI(title="IEEE-CS Admin (local development)", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for module in (auth, admin_counts, admin_domains, admin_rounds, admin_questions, admin_results, config):
    app.include_router(module.router)
