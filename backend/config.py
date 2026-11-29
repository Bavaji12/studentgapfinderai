"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


IS_SERVERLESS = bool(
    os.environ.get("VERCEL")
    or os.environ.get("VERCEL_ENV")
    or os.environ.get("VERCEL_URL")
    or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
)
if not IS_SERVERLESS:
    IS_SERVERLESS = not _is_writable_dir(BASE_DIR / "storage")

DEFAULT_STORAGE_ROOT = Path("/tmp/gapfinder") if IS_SERVERLESS else (BASE_DIR / "storage")


class Settings(BaseSettings):
    """Centralized configuration for GapFinder AI."""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.7-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    secret_key: str = "dev-insecure-change-me-in-production-32chars"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    database_url: str = f"sqlite:///{(DEFAULT_STORAGE_ROOT / 'study_app.db').as_posix()}"
    chroma_db_path: str = str(DEFAULT_STORAGE_ROOT / "chroma_db")
    uploads_dir: str = str(DEFAULT_STORAGE_ROOT / "uploads")

    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"

    max_upload_mb: int = 25
    allow_local_embedding_fallback: bool = IS_SERVERLESS

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def has_gemini_key(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key"


@lru_cache()
def get_settings() -> Settings:
    """Return cached application settings."""
    settings = Settings()
    for target in (settings.uploads_dir, settings.chroma_db_path):
        try:
            Path(target).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return settings
