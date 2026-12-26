"""Avisos de «algo no va bien» para Mari."""

from app.config import settings
from app.database import database_connection
from app.push import send_push
from app.security import panel_url


def notify_pending_alerts() -> int:
    """Envía a Mari los avisos que aún no ha recibido.

    Se llama al crear uno, cuando Mari activa un dispositivo y cada pocos
    minutos, para que ninguno se pierda. Devuelve cuántos se entregaron.
    """
    with database_connection() as connection:
        alerts = connection.execute(
            """
            SELECT ca.id, ca.session_id, ca.body, c.name AS client_name
            FROM client_alerts ca
            JOIN tattoo_sessions ts ON ts.id = ca.session_id
            JOIN clients c ON c.id = ts.client_id
            WHERE ts.artist_id = %s
              AND ca.notified_at IS NULL
              AND ca.resolved_at IS NULL
            ORDER BY ca.created_at
            """,
            (settings.artist_id,),
        ).fetchall()

    delivered = 0
    for alert in alerts:
        text = alert["body"]
        if not send_push(
            None,
            f"{alert['client_name']}: algo no va bien",
            text if len(text) <= 200 else f"{text[:199]}…",
            f"{panel_url()}&sesion={alert['session_id']}",
            tag=f"alerta-{alert['id']}",
        ):
            continue
        delivered += 1
        with database_connection() as connection:
            connection.execute(
                "UPDATE client_alerts SET notified_at = NOW() WHERE id = %s",
                (alert["id"],),
            )
    return delivered
