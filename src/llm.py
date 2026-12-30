"""LangChain LLM factory supporting Gemini, OpenAI, Groq, Anthropic, or offline fallback."""

from __future__ import annotations

import logging
from typing import Any, Optional

from src.config import Settings, load_settings

logger = logging.getLogger(__name__)


def resolve_provider(settings: Optional[Settings] = None) -> str:
    cfg = settings or load_settings()
    if cfg.llm_provider != "auto":
        return cfg.llm_provider
    if cfg.google_api_key:
        return "gemini"
    if cfg.openai_api_key:
        return "openai"
    if cfg.groq_api_key:
        return "groq"
    if cfg.anthropic_api_key:
        return "anthropic"
    return "mock"


def get_chat_model(settings: Optional[Settings] = None) -> Optional[Any]:
    """Return a LangChain ChatModel instance, or None when running in offline mock mode."""
    cfg = settings or load_settings()
    provider = resolve_provider(cfg)

    if provider == "mock":
        return None

    try:
        if provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=cfg.gemini_model,
                google_api_key=cfg.google_api_key,
                temperature=0,
            )
        if provider == "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=cfg.openai_model,
                api_key=cfg.openai_api_key,
                temperature=0,
            )
        if provider == "groq":
            from langchain_groq import ChatGroq

            return ChatGroq(
                model=cfg.groq_model,
                api_key=cfg.groq_api_key,
                temperature=0,
            )
        if provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=cfg.anthropic_model,
                api_key=cfg.anthropic_api_key,
                temperature=0,
            )
    except Exception as exc:
        logger.warning("Could not initialize LLM provider '%s': %s. Falling back to mock parser.", provider, exc)
        return None

    logger.warning("Unknown LLM_PROVIDER '%s'. Falling back to mock parser.", provider)
    return None
