"""Registros diarios: consultas que comparten el cliente y Mari."""

from uuid import UUID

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
