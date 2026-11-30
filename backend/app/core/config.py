"""Environment configuration. Secrets are only ever read from the environment."""
import os
from pathlib import Path

try:  # optional .env loading
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:  # pragma: no cover
    pass

BASE_DIR = Path(__file__).resolve().parents[2]


def _bool(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


class Settings:
    def __init__(self) -> None:
        self.database_url = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'nexaretail.db'}"
        # postgres:// -> postgresql:// for SQLAlchemy
        if self.database_url.startswith("postgres://"):
            self.database_url = self.database_url.replace("postgres://", "postgresql://", 1)
        self.jwt_secret = os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY") or "dev-only-insecure-secret-change-me"
        self.jwt_hours = int(os.getenv("JWT_HOURS", "12"))
        self.frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
        self.demo_mode = _bool(os.getenv("DEMO_MODE"), True)
        self.storage_path = os.getenv("LOCAL_STORAGE_PATH") or str(BASE_DIR / "uploads")
        if not self.demo_mode and self.jwt_secret.startswith("dev-only"):
            raise RuntimeError("Set JWT_SECRET to a random value when DEMO_MODE=false")
        self.google_client_id = os.getenv("GOOGLE_CLIENT_ID", "")  # public OAuth client id; no secret is needed for ID-token sign-in
        self.require_email_verification = _bool(os.getenv("REQUIRE_EMAIL_VERIFICATION"), True)
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.smtp_from = os.getenv("SMTP_FROM", "")
        self.smtp_tls = _bool(os.getenv("SMTP_TLS"), True)
        self.default_currency = os.getenv("DEFAULT_CURRENCY", "INR")
        self.default_timezone = os.getenv("DEFAULT_TIMEZONE", "Asia/Kolkata")
        self.ai_provider = os.getenv("AI_PROVIDER", "rules")


settings = Settings()
