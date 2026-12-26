"""Registros diarios: consultas que comparten el cliente y Mari."""

from uuid import UUID, uuid4

import psycopg
from fastapi import HTTPException, Response, status


def list_logs(connection: psycopg.Connection, session_id: UUID) -> list[dict]:
    return connection.execute(
        """
        SELECT dl.day_number, dl.observation, dl.recorded_at, p.id AS photo_id
        FROM daily_logs dl
        LEFT JOIN photos p ON p.daily_log_id = dl.id
        WHERE dl.session_id = %s
        ORDER BY dl.day_number DESC
        """,
        (session_id,),
    ).fetchall()


def list_messages(connection: psycopg.Connection, session_id: UUID) -> list[dict]:
    """Mensajes de Mari para el cliente, del más nuevo al más antiguo."""
    return connection.execute(
        """
        SELECT id, body, created_at FROM mari_messages
        WHERE session_id = %s
        ORDER BY created_at DESC
        """,
        (session_id,),
    ).fetchall()


def list_alerts(connection: psycopg.Connection, session_id: UUID) -> list[dict]:
    """Avisos de «algo no va bien», del más nuevo al más antiguo."""
    return connection.execute(
        """
        SELECT id, body, created_at, resolved_at FROM client_alerts
        WHERE session_id = %s
        ORDER BY created_at DESC
        """,
        (session_id,),
    ).fetchall()


def photo_response(
    connection: psycopg.Connection, session_id: UUID, photo_id: UUID
) -> Response:
    photo = connection.execute(
        """
        SELECT p.data, p.content_type
        FROM photos p
        JOIN daily_logs dl ON dl.id = p.daily_log_id
        WHERE p.id = %s AND dl.session_id = %s AND p.data IS NOT NULL
        """,
        (photo_id, session_id),
    ).fetchone()

    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró la foto.")

    return Response(
        content=bytes(photo["data"]),
        media_type=photo["content_type"],
        headers={
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


def save_log(
    connection: psycopg.Connection,
    session_id: UUID,
    day: int,
    observation: str | None,
    content_type: str,
    data: bytes,
) -> None:
    """Guarda el registro de un día. Si ya existía, lo reemplaza."""
    log = connection.execute(
        """
        INSERT INTO daily_logs (session_id, day_number, observation)
        VALUES (%s, %s, %s)
        ON CONFLICT (session_id, day_number)
        DO UPDATE SET observation = EXCLUDED.observation, recorded_at = NOW()
        RETURNING id
        """,
        (session_id, day, observation),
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


def delete_session_data(connection: psycopg.Connection, session_id: UUID) -> None:
    """Borra el seguimiento completo.

    No depende del borrado en cascada: hay bases antiguas que no lo tienen.
    """
    connection.execute(
        """
        DELETE FROM photos WHERE daily_log_id IN (
            SELECT id FROM daily_logs WHERE session_id = %s
        )
        """,
        (session_id,),
    )
    connection.execute("DELETE FROM daily_logs WHERE session_id = %s", (session_id,))
    connection.execute("DELETE FROM access_tokens WHERE session_id = %s", (session_id,))
    connection.execute("DELETE FROM tattoo_sessions WHERE id = %s", (session_id,))
