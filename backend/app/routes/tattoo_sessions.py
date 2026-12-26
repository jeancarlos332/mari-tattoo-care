"""Panel de Mari. Todas las rutas exigen la clave de su enlace privado."""

from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.alerts import notify_pending_alerts
from app.calendar import day_number, local_date, local_now, photos_deleted_on, review_is_due
from app.config import settings
from app.database import database_connection
from app.logs import delete_session_data, list_alerts, list_logs, list_messages, photo_response
from app.push import save_subscription, send_push
from app.schemas import (
    AccessLink,
    Alert,
    DailyLog,
    Message,
    PushSubscription,
    ReviewCreate,
    ReviewResult,
    TattooSessionCreate,
    TattooSessionItem,
)
from app.security import (
    create_client_link,
    find_client_link,
    panel_url,
    require_mari,
)

router = APIRouter(
    prefix="/api/tattoo-sessions",
    tags=["Panel de Mari"],
    dependencies=[Depends(require_mari)],
)


def lock_session(connection: psycopg.Connection, session_id: UUID) -> dict:
    session = connection.execute(
        """
        SELECT ts.id, ts.client_id, ts.follow_up_days, ts.tattooed_at,
               c.name AS client_name
        FROM tattoo_sessions ts
        JOIN clients c ON c.id = ts.client_id
        WHERE ts.id = %s AND ts.artist_id = %s
        FOR UPDATE OF ts
        """,
        (session_id, settings.artist_id),
    ).fetchone()

    if session is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "No se encontró el seguimiento solicitado."
        )
    return session


@router.post("", response_model=AccessLink, status_code=status.HTTP_201_CREATED)
def create_tattoo_session(payload: TattooSessionCreate):
    if payload.tattooed_at.tzinfo is None:
        raise HTTPException(422, "La fecha debe incluir la zona horaria.")
    if local_date(payload.tattooed_at) > local_now().date():
        raise HTTPException(422, "La fecha del tatuaje no puede ser futura.")

    with database_connection() as connection:
        client = connection.execute(
            "INSERT INTO clients (name, phone) VALUES (%s, %s) RETURNING id",
            (payload.client_name, payload.client_phone or None),
        ).fetchone()

        session = connection.execute(
            """
            INSERT INTO tattoo_sessions (
                artist_id, client_id, tattoo_description, tattooed_at, follow_up_days
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                settings.artist_id,
                client["id"],
                payload.tattoo_description or None,
                payload.tattooed_at,
                payload.follow_up_days,
            ),
        ).fetchone()

        url, expires_at = create_client_link(
            connection, session["id"], payload.follow_up_days
        )

    return AccessLink(
        session_id=session["id"],
        client_name=payload.client_name,
        access_url=url,
        access_expires_at=expires_at,
    )


@router.get("", response_model=list[TattooSessionItem])
def list_tattoo_sessions(
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                ts.id AS session_id,
                c.name AS client_name,
                c.phone AS client_phone,
                ts.tattoo_description,
                ts.tattooed_at,
                ts.follow_up_days,
                ts.last_reviewed_at,
                COUNT(dl.id) AS photo_count,
                MAX(dl.recorded_at) AS last_photo_at,
                EXISTS (
                    SELECT 1 FROM client_alerts ca
                    WHERE ca.session_id = ts.id AND ca.resolved_at IS NULL
                ) AS needs_attention
            FROM tattoo_sessions ts
            JOIN clients c ON c.id = ts.client_id
            LEFT JOIN daily_logs dl ON dl.session_id = ts.id
            WHERE ts.artist_id = %s
            GROUP BY ts.id, c.id
            ORDER BY ts.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (settings.artist_id, limit, offset),
        ).fetchall()

    today = local_now().date()
    items = []
    for row in rows:
        day = day_number(row["tattooed_at"], today)
        items.append(
            TattooSessionItem(
                **row,
                day_number=day,
                finished=day > row["follow_up_days"],
                review_due=review_is_due(
                    row["tattooed_at"],
                    row["last_reviewed_at"],
                    row["follow_up_days"],
                    today,
                ),
                photos_deleted_on=photos_deleted_on(
                    row["tattooed_at"], row["follow_up_days"]
                ),
            )
        )
    return items


@router.post("/push-subscription", status_code=status.HTTP_204_NO_CONTENT)
def subscribe_mari(payload: PushSubscription) -> None:
    save_subscription(None, payload.endpoint, payload.keys.p256dh, payload.keys.auth)
    notify_pending_alerts()


@router.post("/test-notification", status_code=status.HTTP_204_NO_CONTENT)
def test_notification() -> None:
    delivered = send_push(
        None,
        "Los avisos funcionan",
        "Aquí te llegará el recordatorio para revisar a cada cliente.",
        panel_url(),
        tag="prueba",
    )
    if not delivered:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ningún dispositivo recibió el aviso de prueba."
        )


@router.get("/{session_id}/access-link", response_model=AccessLink)
def get_access_link(session_id: UUID):
    """Enlace vigente del cliente. Si no hay uno recuperable, crea otro."""
    with database_connection() as connection:
        session = lock_session(connection, session_id)
        url, expires_at = find_client_link(connection, session_id) or create_client_link(
            connection, session_id, session["follow_up_days"]
        )

    return AccessLink(
        session_id=session_id,
        client_name=session["client_name"],
        access_url=url,
        access_expires_at=expires_at,
    )


@router.post("/{session_id}/access-link/regenerate", response_model=AccessLink)
def regenerate_access_link(session_id: UUID):
    """Anula el enlace anterior y crea uno nuevo."""
    with database_connection() as connection:
        session = lock_session(connection, session_id)
        url, expires_at = create_client_link(
            connection, session_id, session["follow_up_days"]
        )

    return AccessLink(
        session_id=session_id,
        client_name=session["client_name"],
        access_url=url,
        access_expires_at=expires_at,
    )


@router.get("/{session_id}/logs", response_model=list[DailyLog])
def get_session_logs(session_id: UUID):
    with database_connection() as connection:
        lock_session(connection, session_id)
        return list_logs(connection, session_id)


@router.get("/{session_id}/photos/{photo_id}")
def get_session_photo(session_id: UUID, photo_id: UUID):
    with database_connection() as connection:
        return photo_response(connection, session_id, photo_id)


@router.get("/{session_id}/messages", response_model=list[Message])
def get_session_messages(session_id: UUID):
    with database_connection() as connection:
        lock_session(connection, session_id)
        return list_messages(connection, session_id)


@router.get("/{session_id}/alerts", response_model=list[Alert])
def get_session_alerts(session_id: UUID):
    with database_connection() as connection:
        lock_session(connection, session_id)
        return list_alerts(connection, session_id)


@router.post("/{session_id}/review", response_model=ReviewResult)
def mark_reviewed(session_id: UUID, payload: ReviewCreate | None = None):
    """Marca la revisión y, si lleva mensaje, lo guarda y avisa al cliente."""
    text = payload.message if payload else ""

    with database_connection() as connection:
        lock_session(connection, session_id)
        connection.execute(
            "UPDATE tattoo_sessions SET last_reviewed_at = NOW() WHERE id = %s",
            (session_id,),
        )
        connection.execute(
            """
            UPDATE client_alerts SET resolved_at = NOW()
            WHERE session_id = %s AND resolved_at IS NULL
            """,
            (session_id,),
        )
        if not text:
            return ReviewResult(client_notified=None)

        message = connection.execute(
            """
            INSERT INTO mari_messages (session_id, body) VALUES (%s, %s)
            RETURNING id
            """,
            (session_id, text),
        ).fetchone()
        link = find_client_link(connection, session_id)

    # Ya está guardado: si el aviso no llega, el cliente lo verá al entrar.
    delivered = link is not None and send_push(
        session_id,
        "Mari revisó tu tatuaje",
        text if len(text) <= 200 else f"{text[:199]}…",
        link[0],
        tag=f"mensaje-{message['id']}",
    )
    return ReviewResult(client_notified=bool(delivered))


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tattoo_session(session_id: UUID) -> None:
    with database_connection() as connection:
        session = lock_session(connection, session_id)
        delete_session_data(connection, session_id)
        connection.execute(
            """
            DELETE FROM clients c
            WHERE c.id = %s
              AND NOT EXISTS (SELECT 1 FROM tattoo_sessions WHERE client_id = c.id)
            """,
            (session["client_id"],),
        )
