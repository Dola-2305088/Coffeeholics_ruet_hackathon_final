"""All settings come from environment variables, read once at start."""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "data"
FRONTEND = ROOT / "frontend"


def _list(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def _database_url() -> str:
    """Hosts hand out postgres:// addresses; SQLAlchemy needs the driver's name in them."""
    url = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'golden_hour.db'}")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    city_url: str = os.getenv("CITY_URL", "http://localhost:12027").rstrip("/")
    city_key: str = os.getenv("CITY_KEY", "")
    database_url: str = field(default_factory=_database_url)
    session_secret: str = os.getenv("SESSION_SECRET", "")
    admin_email: str = os.getenv("ADMIN_EMAIL", "admin@goldenhour.example")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "")
    groq_key: str = os.getenv("GROQ_API_KEY", "")
    groq_models: list[str] = field(default_factory=lambda: _list("GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b"))
    groq_vision_models: list[str] = field(default_factory=lambda: _list("GROQ_VISION_MODELS", "qwen/qwen3.8-27b"))
    groq_url: str = os.getenv("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions")
    gemini_url: str = os.getenv("GEMINI_URL", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
    gemini_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_models: list[str] = field(default_factory=lambda: _list("GEMINI_MODELS", "gemini-3.6-flash"))
    llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "8"))


settings = Settings()
