"""Página del cliente. El enlace privado es su única llave."""

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.calendar import day_number, local_now
from app.database import database_connection
from app.logs import list_logs, photo_response
from app.push import save_subscription
from app.schemas import FollowUp, PushSubscription
from app.security import require_client

router = APIRouter(prefix="/api/follow-up", tags=["Cliente"])

# La app reduce la foto antes de enviarla; esto es solo un tope de seguridad.
MAX_PHOTO_BYTES = 5 * 1024 * 1024


def detect_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def build_follow_up(session: dict) -> FollowUp:
    day = day_number(session["tattooed_at"], local_now().date())
    with database_connection() as connection:
        logs = list_logs(connection, session["session_id"])

    return FollowUp(
        **{key: value for key, value in session.items() if key in FollowUp.model_fields},
        day_number=day,
        finished=day > session["follow_up_days"],
        logs=logs,
    )


@router.get("", response_model=FollowUp)
def get_follow_up(session: dict = Depends(require_client)):
    return build_follow_up(session)


@router.put("/today", response_model=FollowUp)
def save_today(
    photo: UploadFile = File(...),
    observation: str = Form(default="", max_length=1000),
    session: dict = Depends(require_client),
):
    """Guarda la foto de hoy. Si ya había una, la reemplaza."""
    day = day_number(session["tattooed_at"], local_now().date())
    if not 1 <= day <= session["follow_up_days"]:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Este seguimiento ya terminó."
        )

    data = photo.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "La foto es demasiado pesada.")

    content_type = detect_image_type(data)
    if content_type is None:
        raise HTTPException(422, "El archivo no es una foto válida.")

    with database_connection() as connection:
        log = connection.execute(
            """
            INSERT INTO daily_logs (session_id, day_number, observation)
            VALUES (%s, %s, %s)
            ON CONFLICT (session_id, day_number)
            DO UPDATE SET observation = EXCLUDED.observation, recorded_at = NOW()
            RETURNING id
            """,
            (session["session_id"], day, observation.strip() or None),
        ).fetchone()

        connection.execute("DELETE FROM photos WHERE daily_log_id = %s", (log["id"],))

        photo_id = uuid4()
        connection.execute(
            """
            INSERT INTO photos (
                id, daily_log_id, storage_key, content_type, size_bytes, data
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (photo_id, log["id"], f"db:{photo_id}", content_type, len(data), data),
        )

    return build_follow_up(session)


@router.get("/photos/{photo_id}")
def get_photo(photo_id: UUID, session: dict = Depends(require_client)):
    with database_connection() as connection:
        return photo_response(connection, session["session_id"], photo_id)


@router.post("/push-subscription", status_code=status.HTTP_204_NO_CONTENT)
def subscribe_client(
    payload: PushSubscription, session: dict = Depends(require_client)
) -> None:
    save_subscription(
        session["session_id"],
        payload.endpoint,
        payload.keys.p256dh,
        payload.keys.auth,
    )
