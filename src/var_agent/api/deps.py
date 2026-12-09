from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from var_agent.config import Settings
from var_agent.llm.base import LLMProvider
from var_agent.retrieval.retriever import LawRetriever


def get_settings(request: Request) -> Settings:
    value: Settings = request.app.state.settings
    return value


def get_retriever(request: Request) -> LawRetriever:
    value: LawRetriever = request.app.state.retriever
    return value


def get_llm_provider(request: Request) -> LLMProvider:
    value: LLMProvider = request.app.state.llm_provider
    return value


def get_session_factory(request: Request) -> sessionmaker[Session]:
    value: sessionmaker[Session] = request.app.state.session_factory
    return value


SettingsDep = Annotated[Settings, Depends(get_settings)]
RetrieverDep = Annotated[LawRetriever, Depends(get_retriever)]
LLMProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]
SessionFactoryDep = Annotated[sessionmaker[Session], Depends(get_session_factory)]
