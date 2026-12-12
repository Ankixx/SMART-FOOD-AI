"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings loaded from `.env` or environment variables."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SmartFood AI API"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://localhost:5174",
        alias="CORS_ORIGINS",
    )

    database_url: str = "postgresql+psycopg://smartfood:CHANGE_ME@localhost:5432/smartfood_ai"
    test_database_url: str = "sqlite+pysqlite:///./test_smartfood.db"

    jwt_secret_key: str = "dev-only-insecure-secret-change-in-env"
    jwt_refresh_secret_key: str = "dev-only-insecure-refresh-secret-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14

    max_failed_login_attempts: int = 5
    lockout_minutes: int = 15
    max_upload_size_mb: int = 10

    open_food_facts_base_url: str = "https://world.openfoodfacts.org"
    open_food_facts_search_url: str = "https://search.openfoodfacts.org/search"
    open_food_facts_user_agent: str = "SmartFoodAI/0.1 (contact@smartfood.local)"
    tesseract_cmd: str = ""
    gemini_api_key: str = ""
    enable_gemini_vision: bool = False
    enable_gemini_assistant: bool = False

    upload_dir: str = "./uploads"
    ml_models_dir: str = "./ml_artifacts"
    apk_storage_dir: str = "./apk_releases"
    apk_max_upload_mb: int = Field(250, ge=1, le=500)
    android_build_tools_dir: str = ""
    apk_approved_package: str = ""
    apk_approved_cert_sha256: str = ""
    # Fail closed until the owner authorizes public distribution.
    enable_public_apk_downloads: bool = False

    # Minimum probability confidence required before presenting an ML prediction as reliable.
    # Predictions below this threshold abstain with status="low_confidence".
    nova_min_confidence: float = 0.50
    nutrition_grade_min_confidence: float = 0.45

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.enable_gemini_vision and self.gemini_api_key.strip())

    @property
    def is_gemini_assistant_configured(self) -> bool:
        return bool(self.enable_gemini_assistant and self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
