"""Envío de notificaciones web push."""

import base64
import json
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pywebpush import WebPushException, webpush
from requests import RequestException

from app.config import settings
from app.database import database_connection

logger = logging.getLogger("uvicorn.error")

# El servidor hace peticiones a estas direcciones: solo se aceptan las de los
# servicios de notificaciones de los navegadores.
PUSH_HOSTS = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)


def _public_key() -> str:
    padded = settings.vapid_private_key + "=" * (-len(settings.vapid_private_key) % 4)
    private_value = int.from_bytes(base64.urlsafe_b64decode(padded), "big")
    point = (
        ec.derive_private_key(private_value, ec.SECP256R1())
        .public_key()
        .public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    )
    return base64.urlsafe_b64encode(point).decode().rstrip("=")


PUBLIC_KEY = _public_key()

# Último envío, para diagnosticar desde /health/database. Sin datos personales.
last_push: dict | None = None


def is_push_service(endpoint: str) -> bool:
    try:
        url = urlsplit(endpoint)
        host, port = url.hostname or "", url.port
    except ValueError:
        return False
    return (
        url.scheme == "https"
        and port in (None, 443)
        and any(host == item or host.endswith(f".{item}") for item in PUSH_HOSTS)
    )


def save_subscription(
    session_id: UUID | None, endpoint: str, p256dh: str, auth: str
) -> None:
    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO push_subscriptions (session_id, endpoint, p256dh, auth)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (COALESCE(session_id::text, 'mari'), endpoint)
            DO UPDATE SET p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth
            """,
            (session_id, endpoint, p256dh, auth),
        )


def send_push(session_id: UUID | None, title: str, body: str, url: str, tag: str) -> int:
    """Envía a los dispositivos del cliente (o de Mari si es None).

    Devuelve cuántos la recibieron.
    """
    with database_connection() as connection:
        subscriptions = connection.execute(
            """
            SELECT id, endpoint, p256dh, auth FROM push_subscriptions
            WHERE session_id IS NOT DISTINCT FROM %s
            """,
            (session_id,),
        ).fetchall()

    # Formato que entiende el service worker de Angular.
    payload = json.dumps(
        {
            "notification": {
                "title": title,
                "body": body,
                "icon": "/icons/icon-192x192.png",
                "badge": "/icons/badge-96x96.png",
                "lang": "es",
                "tag": tag,
                # Vibra, suena aunque reemplace a otra y no se cierra sola.
                "renotify": True,
                "vibrate": [200, 100, 200],
                "requireInteraction": True,
                "data": {
                    "onActionClick": {
                        "default": {"operation": "navigateLastFocusedOrOpen", "url": url}
                    }
                },
            }
        }
    )

    delivered = 0
    errors = []
    for item in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": item["endpoint"],
                    "keys": {"p256dh": item["p256dh"], "auth": item["auth"]},
                },
                data=payload,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
                ttl=12 * 60 * 60,
                # Entrega inmediata, aunque el celular esté en reposo.
                headers={"Urgency": "high"},
                timeout=10,
            )
            delivered += 1
        except WebPushException as error:
            code = error.response.status_code if error.response is not None else None
            errors.append(code)
            if code in (404, 410):
                # El dispositivo desactivó las notificaciones.
                with database_connection() as connection:
                    connection.execute(
                        "DELETE FROM push_subscriptions WHERE id = %s", (item["id"],)
                    )
            else:
                logger.warning("Notificación rechazada (código %s)", code)
        except (RequestException, ValueError) as error:
            errors.append(type(error).__name__)
            logger.warning("No se pudo enviar la notificación: %s", type(error).__name__)

    global last_push
    last_push = {
        "to": "mari" if session_id is None else "client",
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "devices": len(subscriptions),
        "delivered": delivered,
        "errors": errors,
    }
    return delivered


def count_mari_devices() -> int:
    with database_connection() as connection:
        return connection.execute(
            "SELECT COUNT(*) AS total FROM push_subscriptions WHERE session_id IS NULL"
        ).fetchone()["total"]
