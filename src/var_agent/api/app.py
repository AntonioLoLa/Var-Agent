"""FastAPI app. Heavy singletons are built once at startup; the frontend has its own container."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from opentelemetry import trace

from var_agent.api.routers import evaluation, examples, health, incidents
from var_agent.config import Settings, get_settings
from var_agent.db.session import make_session_factory
from var_agent.llm.factory import build_llm_provider
from var_agent.observability import configure_observability, instrument_fastapi
from var_agent.retrieval.retriever import LawRetriever


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = get_settings()
    app.state.settings = settings
    app.state.retriever = LawRetriever(
        model_name=settings.embedding_model, top_k=settings.retrieval_top_k
    )
    app.state.llm_provider = build_llm_provider(settings)
    app.state.session_factory = make_session_factory(settings.database_url)
    yield


def create_app() -> FastAPI:
    configure_observability(get_settings())
    app = FastAPI(
        title="VAR Agent",
        description="AI-powered football VAR decision system — local-first, agentic, RAG-grounded.",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def trace_id_header(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        context = trace.get_current_span().get_span_context()
        if context.is_valid:
            response.headers["X-Trace-Id"] = format(context.trace_id, "032x")
        return response

    instrument_fastapi(app)
    for router in (health.router, incidents.router, examples.router, evaluation.router):
        app.include_router(router, prefix="/api")
    return app


app = create_app()
