import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from scraper.logging_config import get_logger

logger = get_logger("auth.credentials")


class AuthenticationError(Exception):
    pass


@dataclass
class Credentials:
    email: str
    password: str
    totp_secret: Optional[str] = None

    @classmethod
    def from_env(cls, env_path: str = ".env") -> "Credentials":
        path = Path(env_path)
        if path.exists():
            load_dotenv(path)
            logger.info("env_loaded", path=str(path))
        else:
            logger.warning("env_not_found", path=str(path))

        email = os.getenv("LINKEDIN_EMAIL")
        password = os.getenv("LINKEDIN_PASSWORD")
        totp_secret = os.getenv("LINKEDIN_TOTP_SECRET")

        if not email:
            raise AuthenticationError("LINKEDIN_EMAIL not set in environment or .env")
        if not password:
            raise AuthenticationError("LINKEDIN_PASSWORD not set in environment or .env")

        logger.info(
            "credentials_loaded",
            email_masked=cls._mask_email(email),
            has_totp=totp_secret is not None,
        )
        return cls(email=email, password=password, totp_secret=totp_secret)

    def mask_email(self) -> str:
        return self._mask_email(self.email)

    @staticmethod
    def _mask_email(email: str) -> str:
        parts = email.split("@")
        if len(parts) == 2:
            username = parts[0]
            if len(username) <= 2:
                masked = username[0] + "***"
            else:
                masked = username[:2] + "***"
            return f"{masked}@{parts[1]}"
        return "***"
