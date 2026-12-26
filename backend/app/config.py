import os
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PUBLISHED_APP_URL = "https://mari-tattoo-care.vercel.app"


class Settings(BaseSettings):
    app_name: str = "Mari Tattoo Care API"
    environment: str = "development"
    frontend_origins: str = "http://localhost:4200"
    frontend_base_url: str = Field(
        default="http://localhost:4200", validate_default=True
    )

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

    # Días extra, al terminar, para que el cliente vea y guarde sus fotos.
    client_grace_days: int = Field(default=15, ge=0, le=365)
    # Días tras el final en que se borran las fotos (los textos se conservan).
    photo_retention_days: int = Field(default=30, ge=15, le=3650)

    @field_validator("frontend_base_url", mode="after")
    @classmethod
    def usable_app_url(cls, value: str) -> str:
        url = urlsplit(value.strip())
        if url.scheme not in ("http", "https") or not url.hostname:
            raise ValueError(
                f"FRONTEND_BASE_URL debe ser una dirección como {PUBLISHED_APP_URL}"
            )
        # Render define RENDER. Allí la app nunca está en localhost: es el valor
        # por defecto o el del ejemplo, y dejaría sin conexión a la publicada.
        if os.environ.get("RENDER") and url.hostname in ("localhost", "127.0.0.1"):
            return PUBLISHED_APP_URL
        return f"{url.scheme}://{url.netloc}"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
