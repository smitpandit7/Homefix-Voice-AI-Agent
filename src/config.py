"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    google_api_key: str
    gemini_model: str
    openai_api_key: str
    openai_model: str
    groq_api_key: str
    groq_model: str
    anthropic_api_key: str
    anthropic_model: str

    langchain_tracing_v2: bool
    langchain_api_key: str
    langchain_project: str

    postgres_url: str
    mongodb_url: str
    mongodb_db: str
    use_local_db: bool

    rag_similarity_threshold: float
    max_ivr_retries: int
    service_date: str

    data_dir: Path
    output_dir: Path
    docs_dir: Path


def load_settings() -> Settings:
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "auto").lower(),
        google_api_key=os.getenv("GOOGLE_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
        langchain_tracing_v2=(
            os.getenv("LANGCHAIN_TRACING_V2", "").lower() == "true"
            or os.getenv("LANGSMITH_TRACING", "").lower() == "true"
        ),
        langchain_api_key=os.getenv("LANGCHAIN_API_KEY") or os.getenv("LANGSMITH_API_KEY", ""),
        langchain_project=(
            os.getenv("LANGCHAIN_PROJECT")
            or os.getenv("LANGSMITH_PROJECT")
            or "voice-ai-repair-agent"
        ),
        postgres_url=os.getenv(
            "POSTGRES_URL",
            "postgresql://repair_user:repair_pass@localhost:5432/repair_agent_db",
        ),
        mongodb_url=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        mongodb_db=os.getenv("MONGODB_DB", "repair_agent_db"),
        use_local_db=os.getenv("USE_LOCAL_DB", "false").lower() == "true",
        rag_similarity_threshold=float(os.getenv("RAG_SIMILARITY_THRESHOLD", "0.28")),
        max_ivr_retries=int(os.getenv("MAX_IVR_RETRIES", "1")),
        service_date=os.getenv("SERVICE_DATE", "2026-12-31"),
        data_dir=PROJECT_ROOT / "data",
        output_dir=PROJECT_ROOT / "outputs",
        docs_dir=PROJECT_ROOT / "docs",
    )


SLOTS: list[str] = ["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]

SLOT_TIMES: dict[str, tuple[str, str]] = {
    "09:00-11:00": ("09:00:00", "11:00:00"),
    "11:00-13:00": ("11:00:00", "13:00:00"),
    "14:00-16:00": ("14:00:00", "16:00:00"),
    "16:00-18:00": ("16:00:00", "18:00:00"),
}
