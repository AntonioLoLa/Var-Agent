"""FastAPI application factory.

Expensive singletons (the embedding model + FAISS index behind
`LawRetriever`, the LLM provider) are built exactly once at startup via the
lifespan context manager and stored on `app.state` — never per-request. The
static frontend is served from the same process on `/` so a single
`uvicorn` command is enough to run both the API and the UI locally, with no
CORS configuration needed for the common case.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from var_agent.api.routers import health, incidents
from var_agent.config import PROJECT_ROOT, Settings, get_settings
from var_agent.db.session import make_session_factory
from var_agent.llm.factory import build_llm_provider
from var_agent.retrieval.retriever import LawRetriever

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = get_settings()
    app.state.settings = settings
    app.state.retriever = LawRetriever(model_name=settings.embedding_model)
    app.state.llm_provider = build_llm_provider(settings)
    app.state.session_factory = make_session_factory(settings.database_url)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="VAR Agent",
        description="AI-powered football VAR decision system — local-first, agentic, RAG-grounded.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(incidents.router, prefix="/api")

    frontend_dir = PROJECT_ROOT / "frontend"
    if frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app


app = create_app()
