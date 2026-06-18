"""Application settings loaded from environment / .env file."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Manager (platform) bot
    manager_bot_token: str = "1111111111:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"

    # Demo mode: the manager bot also serves simulated tenants via /demo.
    demo_mode: bool = True

    # Fernet key for encrypting child-bot tokens at rest ("" -> ephemeral key)
    encryption_key: str = ""

    # Database
    database_url: str = "sqlite+aiosqlite:///./crm.db"

    # Admin panel
    admin_password: str = "admin"
    session_secret: str = "change-this-to-a-long-random-string"
    web_host: str = "0.0.0.0"
    web_port: int = 8000

    # Redis (optional, for FSM storage)
    redis_url: str = ""

    # Webhook mode — required on Render free (long-polling dies when the web
    # service spins down). Set WEBHOOK_URL or rely on Render's RENDER_EXTERNAL_URL.
    webhook_url: str = ""
    webhook_secret: str = ""  # X-Telegram-Bot-Api-Secret-Token; derived if empty

    @property
    def use_redis_fsm(self) -> bool:
        return bool(self.redis_url)

    @property
    def effective_webhook_secret(self) -> str:
        if self.webhook_secret:
            return self.webhook_secret
        tail = self.manager_bot_token.split(":")[-1]
        return tail[:16] if tail else "managed-bot-crm"


settings = Settings()
