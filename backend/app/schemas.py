from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.push import is_push_service


class TattooSessionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_name: str = Field(min_length=2, max_length=150)
    client_phone: str | None = Field(default=None, max_length=30)
    tattoo_description: str | None = Field(default=None, max_length=2000)
    tattooed_at: datetime
    follow_up_days: int = Field(default=30, ge=1, le=365)


class AccessLink(BaseModel):
    session_id: UUID
    client_name: str
    access_url: str
    access_expires_at: datetime


class TattooSessionItem(BaseModel):
    session_id: UUID
    client_name: str
    client_phone: str | None
    tattoo_description: str | None
    tattooed_at: datetime
    follow_up_days: int
    day_number: int
    finished: bool
    photo_count: int
    last_photo_at: datetime | None
    last_reviewed_at: datetime | None
    review_due: bool
    needs_attention: bool
    photos_deleted_on: date


class DailyLog(BaseModel):
    day_number: int
    observation: str | None
    recorded_at: datetime
    photo_id: UUID | None


class Message(BaseModel):
    id: UUID
    body: str
    created_at: datetime


class Alert(Message):
    resolved_at: datetime | None


class AlertCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=3, max_length=1000)


class AlertResult(BaseModel):
    mari_notified: bool
    alerts: list[Alert]


class ReviewCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(default="", max_length=1000)


class ReviewResult(BaseModel):
    # None: la revisión no llevaba mensaje.
    client_notified: bool | None


class FollowUp(BaseModel):
    client_name: str
    artist_name: str
    tattoo_description: str | None
    tattooed_at: datetime
    follow_up_days: int
    day_number: int
    finished: bool
    logs: list[DailyLog]
    messages: list[Message]
    alerts: list[Alert]
    # Último día para ver y guardar las fotos.
    photos_until: date


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


class PushSubscription(BaseModel):
    endpoint: str = Field(max_length=2000)
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def known_push_service(cls, value: str) -> str:
        if not is_push_service(value):
            raise ValueError("Servicio de notificaciones no reconocido.")
        return value
