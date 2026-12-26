"""Recordatorios diarios. Se revisan cada pocos minutos y nunca se repiten."""

import asyncio
import logging
from datetime import date, datetime, timedelta
from uuid import UUID

from app.alerts import notify_pending_alerts
from app.calendar import day_number, local_date, local_now, photos_deleted_on, review_is_due
from app.config import settings
from app.database import database_connection
from app.push import send_push
from app.security import find_client_link, panel_url

logger = logging.getLogger("uvicorn.error")

CHECK_EVERY_SECONDS = 30 * 60
LAST_HOUR = 21  # No molestar de noche.
FAREWELL_DAYS = 3  # Intentos del aviso final, si no se pudo entregar.
REVIEW_NOTICES = 2  # A los 3 días y, si sigue pendiente, al siguiente.


def _send_once(
    session_id: UUID,
    kind: str,
    today: date,
    recipient: UUID | None,
    title: str,
    body: str,
    url: str,
) -> bool:
    """Reserva el aviso de hoy antes de enviarlo, para no duplicarlo."""
    with database_connection() as connection:
        claimed = connection.execute(
            """
            INSERT INTO sent_reminders (session_id, kind, sent_on)
            VALUES (%s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING session_id
            """,
            (session_id, kind, today),
        ).fetchone()

    if claimed is None:
        return False

    if send_push(recipient, title, body, url, tag=f"{kind}-{session_id}"):
        return True

    # Nadie lo recibió: se libera para volver a intentarlo.
    with database_connection() as connection:
        connection.execute(
            """
            DELETE FROM sent_reminders
            WHERE session_id = %s AND kind = %s AND sent_on = %s
            """,
            (session_id, kind, today),
        )
    return False


def _remind_client(session: dict, day: int, today: date) -> bool:
    with database_connection() as connection:
        link = find_client_link(connection, session["id"])

    if link is None:
        return False

    return _send_once(
        session["id"],
        "daily_photo",
        today,
        recipient=session["id"],
        title="Es hora de la foto de tu tatuaje",
        body=f"Día {day} de {session['follow_up_days']}: sube la foto de hoy para Mari.",
        url=link[0],
    )


def _say_goodbye(session: dict, today: date) -> bool:
    """Al terminar, invita al cliente a guardar sus fotos."""
    with database_connection() as connection:
        link = find_client_link(connection, session["id"])

    if link is None:
        return False

    last_day = min(
        photos_deleted_on(session["tattooed_at"], session["follow_up_days"])
        - timedelta(days=1),
        local_date(link[1]),
    )
    return _send_once(
        session["id"],
        "farewell",
        today,
        recipient=session["id"],
        title="¡Completaste tu seguimiento!",
        body=f"Guarda tus fotos antes del {last_day:%d/%m/%Y}.",
        url=link[0],
    )


def delete_old_photos(today: date) -> int:
    """Borra las fotos vencidas para cuidar el espacio y la privacidad."""
    with database_connection() as connection:
        return connection.execute(
            """
            DELETE FROM photos p
            USING daily_logs dl, tattoo_sessions ts
            WHERE dl.id = p.daily_log_id
              AND ts.id = dl.session_id
              AND (ts.tattooed_at AT TIME ZONE %s)::date
                  + ts.follow_up_days + %s <= %s
            """,
            (settings.timezone, settings.photo_retention_days, today),
        ).rowcount


def _remind_mari(session: dict, day: int, today: date) -> bool:
    photos = session["photo_count"]
    if photos == 0:
        detail = "Aún no ha subido fotos."
    elif photos == 1:
        detail = "Tiene 1 foto."
    else:
        detail = f"Tiene {photos} fotos."

    return _send_once(
        session["id"],
        "mari_review",
        today,
        recipient=None,
        title=f"Revisa el tatuaje de {session['client_name']}",
        body=f"Va en el día {day}. {detail}",
        url=f"{panel_url()}&sesion={session['id']}",
    )


def send_due_reminders(now: datetime | None = None) -> int:
    now = now or local_now()
    today = now.date()
    remind_clients = settings.client_reminder_hour <= now.hour < LAST_HOUR
    remind_mari = settings.mari_reminder_hour <= now.hour < LAST_HOUR

    if not (remind_clients or remind_mari):
        return 0

    with database_connection() as connection:
        sessions = connection.execute(
            """
            SELECT
                ts.id, ts.tattooed_at, ts.follow_up_days, ts.last_reviewed_at,
                c.name AS client_name,
                (SELECT COUNT(*) FROM daily_logs dl
                    WHERE dl.session_id = ts.id) AS photo_count,
                (SELECT MAX(dl.day_number) FROM daily_logs dl
                    WHERE dl.session_id = ts.id) AS last_day,
                (SELECT COUNT(*) FROM sent_reminders sr
                    WHERE sr.session_id = ts.id
                      AND sr.kind = 'mari_review'
                      AND (ts.last_reviewed_at IS NULL
                           OR sr.sent_on > (ts.last_reviewed_at AT TIME ZONE %s)::date)
                ) AS review_notices,
                EXISTS (SELECT 1 FROM sent_reminders sr
                    WHERE sr.session_id = ts.id AND sr.kind = 'farewell'
                ) AS said_goodbye
            FROM tattoo_sessions ts
            JOIN clients c ON c.id = ts.client_id
            WHERE ts.active
              AND ts.artist_id = %s
              AND ts.tattooed_at > NOW() - ((ts.follow_up_days + %s) * INTERVAL '1 day')
            """,
            (settings.timezone, settings.artist_id, FAREWELL_DAYS + 1),
        ).fetchall()

    sent = 0
    for session in sessions:
        day = day_number(session["tattooed_at"], today)

        # Un fallo con un cliente no debe dejar a los demás sin aviso.
        try:
            if (
                remind_clients
                and 2 <= day <= session["follow_up_days"]
                and session["last_day"] != day
            ):
                sent += _remind_client(session, day, today)

            if (
                remind_clients
                and 1 <= day - session["follow_up_days"] <= FAREWELL_DAYS
                and session["photo_count"]
                and not session["said_goodbye"]
            ):
                sent += _say_goodbye(session, today)

            if (
                remind_mari
                and session["review_notices"] < REVIEW_NOTICES
                and review_is_due(
                    session["tattooed_at"],
                    session["last_reviewed_at"],
                    session["follow_up_days"],
                    today,
                )
            ):
                sent += _remind_mari(session, day, today)
        except Exception:
            logger.exception("Falló el recordatorio de la sesión %s", session["id"])

    return sent


async def reminder_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(notify_pending_alerts)
            sent = await asyncio.to_thread(send_due_reminders)
            if sent:
                logger.info("Recordatorios enviados: %s", sent)

            deleted = await asyncio.to_thread(delete_old_photos, local_now().date())
            if deleted:
                logger.info("Fotos vencidas borradas: %s", deleted)
        except Exception:
            logger.exception("Falló la revisión de recordatorios")

        await asyncio.sleep(CHECK_EVERY_SECONDS)
