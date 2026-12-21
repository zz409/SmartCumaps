"""Runtime configuration for the Smart Cumaps campus agent backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _database_path() -> str:
    value = os.getenv("DATABASE_PATH")
    if not value:
        return str(BACKEND_ROOT / "data" / "campus.db")
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BACKEND_ROOT / path
    return str(path)


def _load_dotenv() -> None:
    """Load backend/.env if python-dotenv is installed (optional convenience)."""
    env_file = BACKEND_ROOT / ".env"
    if not env_file.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_file, override=False)
    except Exception:
        # A hand-written KEY=VALUE file is still usable without python-dotenv.
        try:
            for raw_line in env_file.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        except OSError:
            pass


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    ollama_model: str
    ollama_timeout: float
    database_path: str
    force_fallback: bool

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        return cls(
            ollama_base_url=base_url or "http://127.0.0.1:11434",
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip() or "qwen2.5:3b",
            ollama_timeout=_env_float("OLLAMA_TIMEOUT", 120.0),
            database_path=_database_path(),
            force_fallback=_env_bool("CAMPUS_AGENT_FORCE_FALLBACK", False),
        )
