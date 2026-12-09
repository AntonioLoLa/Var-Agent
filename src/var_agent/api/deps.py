"""Request-scoped dependencies pulled from the singletons built at startup
(see `api/app.py`'s lifespan). Keeping this file tiny and explicit is
preferable to a general-purpose DI container for a project this size."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from var_agent.config import Settings
from var_agent.llm.base import LLMProvider
from var_agent.retrieval.retriever import LawRetriever


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_retriever(request: Request) -> LawRetriever:
    return request.app.state.retriever


def get_llm_provider(request: Request) -> LLMProvider:
    return request.app.state.llm_provider


def get_session_factory(request: Request) -> sessionmaker[Session]:
    return request.app.state.session_factory


SettingsDep = Annotated[Settings, Depends(get_settings)]
RetrieverDep = Annotated[LawRetriever, Depends(get_retriever)]
LLMProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]
SessionFactoryDep = Annotated[sessionmaker, Depends(get_session_factory)]
