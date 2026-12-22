from uuid import UUID

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Mari Tattoo Care API"
    environment: str = "development"
    frontend_origins: str = "http://localhost:4200"
    frontend_base_url: str = "http://localhost:4200"

    database_url: str
    token_encryption_key: str

    # Clave del enlace privado de Mari (sustituye al inicio de sesión).
    mari_panel_key: str = Field(min_length=24)

    # Artista único de la app. Se crea sola la primera vez.
    artist_id: UUID = UUID("aacd1cd1-150e-4b22-a146-129e756c98e2")
    artist_name: str = "Mari"
    artist_email: str = "mari@mari-tattoo-care.local"

    vapid_private_key: str
    vapid_subject: str = Field(pattern=r"^(mailto:.+@.+|https://.+)$")

    timezone: str = "America/Bogota"
    client_reminder_hour: int = Field(default=10, ge=0, le=20)
    mari_reminder_hour: int = Field(default=9, ge=0, le=20)
    review_after_days: int = Field(default=3, ge=1, le=30)
    review_repeat: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
