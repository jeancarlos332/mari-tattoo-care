"""Página del cliente. El enlace privado es su única llave."""

from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.alerts import notify_pending_alerts
from app.calendar import day_number, local_date, local_now, photos_deleted_on
from app.database import database_connection
from app.logs import list_alerts, list_logs, list_messages, photo_response, save_log
from app.push import save_subscription
from app.schemas import AlertCreate, AlertResult, FollowUp, PushSubscription
from app.security import require_client

router = APIRouter(prefix="/api/follow-up", tags=["Cliente"])

# La app reduce la foto antes de enviarla; esto es solo un tope de seguridad.
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_ALERTS_PER_DAY = 5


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
        messages = list_messages(connection, session["session_id"])
        alerts = list_alerts(connection, session["session_id"])

    # Las fotos se borran al empezar ese día; el enlace puede vencer antes.
    photos_until = min(
        photos_deleted_on(session["tattooed_at"], session["follow_up_days"])
        - timedelta(days=1),
        local_date(session["access_expires_at"]),
    )

    return FollowUp(
        **{key: value for key, value in session.items() if key in FollowUp.model_fields},
        day_number=day,
        finished=day > session["follow_up_days"],
        logs=logs,
        messages=messages,
        alerts=alerts,
        photos_until=photos_until,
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
        save_log(
            connection,
            session["session_id"],
            day,
            observation.strip() or None,
            content_type,
            data,
        )

    return build_follow_up(session)


@router.post("/alert", response_model=AlertResult)
def report_problem(payload: AlertCreate, session: dict = Depends(require_client)):
    """«Algo no va bien»: avisa a Mari en el momento, a cualquier hora."""
    session_id = session["session_id"]

    with database_connection() as connection:
        connection.execute(
            "SELECT 1 FROM tattoo_sessions WHERE id = %s FOR UPDATE", (session_id,)
        )
        recent = connection.execute(
            """
            SELECT COUNT(*) AS total FROM client_alerts
            WHERE session_id = %s AND created_at > NOW() - INTERVAL '1 day'
            """,
            (session_id,),
        ).fetchone()
        if recent["total"] >= MAX_ALERTS_PER_DAY:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Ya enviaste varios avisos hoy."
            )

        alert = connection.execute(
            """
            INSERT INTO client_alerts (session_id, body) VALUES (%s, %s)
            RETURNING id
            """,
            (session_id, payload.message),
        ).fetchone()
        alerts = list_alerts(connection, session_id)

    notify_pending_alerts()
    with database_connection() as connection:
        notified = connection.execute(
            "SELECT notified_at IS NOT NULL AS ok FROM client_alerts WHERE id = %s",
            (alert["id"],),
        ).fetchone()
    return AlertResult(mari_notified=bool(notified and notified["ok"]), alerts=alerts)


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
