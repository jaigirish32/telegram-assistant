from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    TELEGRAM_BOT_TOKEN: str = Field(..., description="Telegram bot token from BotFather")
    AZURE_OPENAI_API_KEY: str = Field(..., description="Azure OpenAI API key")
    AZURE_OPENAI_ENDPOINT: str = Field(..., description="Azure OpenAI endpoint URL")
    AZURE_OPENAI_DEPLOYMENT: str = Field(..., description="Azure OpenAI deployment name")
    AZURE_OPENAI_API_VERSION: str = Field(default="2024-10-01-preview", description="Azure OpenAI API version")
    DATABASE_URL: str = Field(..., description="PostgreSQL connection string")
    WEBHOOK_URL: str = Field(default="", description="Public HTTPS URL for production webhook")
    ENV: str = Field(default="development", description="Environment: development or production")
    GOOGLE_SERVICE_ACCOUNT_FILE: str = Field(..., description="Path to Google service account JSON")
    GOOGLE_SHEET_ID: str = Field(default="", description="ID of the expense tracking spreadsheet")
    AUTHORIZED_USER_IDS: list[int] = Field(default_factory=list, description="Telegram user IDs allowed to use the bot")

    @field_validator("AUTHORIZED_USER_IDS", mode="before")
    @classmethod
    def parse_user_ids(cls, v):
        if isinstance(v, str):
            return [int(x.strip()) for x in v.split(",") if x.strip()]
        return v

settings = Settings()