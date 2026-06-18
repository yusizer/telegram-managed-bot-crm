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

    @property
    def use_redis_fsm(self) -> bool:
        return bool(self.redis_url)


settings = Settings()
