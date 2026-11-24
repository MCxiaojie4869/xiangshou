from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "sqlite:///./xiangshou.db"
    JWT_SECRET_KEY: str = "xiangshou-dev-secret-key-change-in-production-32bytes"
    JWT_EXPIRE_HOURS: int = 168
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    LOGIN_MAX_FAILED_ATTEMPTS: int = 5
    LOGIN_LOCK_MINUTES: int = 5
    EXPOSE_DEV_VERIFICATION_CODE: bool = True
    CORS_ORIGINS: str = "*"

    # Phase 3: AI box recognition, external barcode cache & APScheduler
    AI_RECOGNIZE_MODE: str = "mock"
    QWEN_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    QWEN_API_KEY: str = ""
    QWEN_VL_MODEL: str = "qwen-vl-ocr"
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_MODEL: str = "deepseek-flash"
    BARCODE_API_URL: str = ""
    BARCODE_API_KEY: str = ""
    ENABLE_SCHEDULER: bool = True
    AI_REQUEST_TIMEOUT: float = 45.0

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative sqlite:///./ paths against backend/ so CWD does not matter."""
        prefix = "sqlite:///./"
        if self.DATABASE_URL.startswith(prefix):
            rel_path = self.DATABASE_URL[len(prefix) :]
            abs_path = (BASE_DIR / rel_path).resolve().as_posix()
            return f"sqlite:///{abs_path}"
        return self.DATABASE_URL


settings = Settings()
