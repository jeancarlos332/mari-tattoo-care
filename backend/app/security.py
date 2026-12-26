"""Accesos sin inicio de sesión: enlace privado de Mari y de cada cliente."""

import hashlib
import secrets
from uuid import UUID

import psycopg
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Header, HTTPException, status

from app.config import settings
from app.database import database_connection

cipher = Fernet(settings.token_encryption_key.encode("utf-8"))


def require_mari(x_panel_key: str = Header(default="")) -> None:
    if not secrets.compare_digest(
        x_panel_key.encode("utf-8"), settings.mari_panel_key.encode("utf-8")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Abre el panel con el enlace privado de Mari.",
        )


def require_client(x_follow_up_token: str = Header(default="")) -> dict:
    """Devuelve la sesión del cliente a la que da acceso su enlace."""
    token_hash = hashlib.sha256(x_follow_up_token.encode("utf-8")).hexdigest()

    with database_connection() as connection:
        session = connection.execute(
            """
            SELECT
                ts.id AS session_id,
                c.name AS client_name,
                a.name AS artist_name,
                ts.tattoo_description,
                ts.tattooed_at,
                ts.follow_up_days,
                at.expires_at + %s * INTERVAL '1 day' AS access_expires_at
            FROM access_tokens at
            JOIN tattoo_sessions ts ON ts.id = at.session_id
            JOIN clients c ON c.id = ts.client_id
            JOIN artists a ON a.id = ts.artist_id
            WHERE at.token_hash = %s
              AND at.expires_at + %s * INTERVAL '1 day' > NOW()
              AND at.revoked_at IS NULL
              AND ts.active
              AND a.active
            """,
            (settings.client_grace_days, token_hash, settings.client_grace_days),
        ).fetchone()

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El enlace no es válido, ha vencido o ya no está disponible.",
        )

    return session


def client_url(raw_token: str) -> str:
    return f"{settings.frontend_base_url.rstrip('/')}/seguimiento?token={raw_token}"


def panel_url() -> str:
    return f"{settings.frontend_base_url.rstrip('/')}/mari?clave={settings.mari_panel_key}"


def find_client_link(
    connection: psycopg.Connection, session_id: UUID
) -> tuple[str, object] | None:
    """Enlace vigente del cliente, o None si no hay uno recuperable."""
    row = connection.execute(
        """
        SELECT token_encrypted, expires_at + %s * INTERVAL '1 day' AS expires_at
        FROM access_tokens
        WHERE session_id = %s AND revoked_at IS NULL
          AND expires_at + %s * INTERVAL '1 day' > NOW()
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (settings.client_grace_days, session_id, settings.client_grace_days),
    ).fetchone()

    if row is None or not row["token_encrypted"]:
        return None

    try:
        raw_token = cipher.decrypt(row["token_encrypted"].encode()).decode()
    except InvalidToken:
        # La clave de cifrado cambió.
        return None

    return client_url(raw_token), row["expires_at"]


def create_client_link(
    connection: psycopg.Connection, session_id: UUID, days: int
) -> tuple[str, object]:
    """Crea un enlace nuevo y anula los anteriores."""
    connection.execute(
        """
        UPDATE access_tokens SET revoked_at = NOW()
        WHERE session_id = %s AND revoked_at IS NULL
        """,
        (session_id,),
    )
    # Las notificaciones llevan el enlace: un dispositivo que entró con el
    # enlace anulado no debe recibir el nuevo.
    connection.execute(
        "DELETE FROM push_subscriptions WHERE session_id = %s", (session_id,)
    )

    raw_token = secrets.token_urlsafe(32)
    row = connection.execute(
        """
        INSERT INTO access_tokens (session_id, token_hash, token_encrypted, expires_at)
        VALUES (%s, %s, %s, NOW() + (%s * INTERVAL '1 day'))
        RETURNING expires_at + %s * INTERVAL '1 day' AS expires_at
        """,
        (
            session_id,
            hashlib.sha256(raw_token.encode()).hexdigest(),
            cipher.encrypt(raw_token.encode()).decode(),
            days,
            settings.client_grace_days,
        ),
    ).fetchone()

    return client_url(raw_token), row["expires_at"]
