"""Evita que el plan gratuito de Render duerma el servidor durante el día.

Render lo duerme tras 15 minutos sin visitas, y dormido no envía recordatorios.
El cron de Vercel lo despierta por la mañana y desde ahí se visita a sí mismo.
De noche duerme: los servicios comparten 750 horas gratis al mes.
"""

import asyncio
import logging
import os

import requests

from app.calendar import local_now

logger = logging.getLogger("uvicorn.error")

EVERY_SECONDS = 10 * 60
FIRST_HOUR, LAST_HOUR = 8, 21


def visit_self() -> bool:
    """Render define RENDER_EXTERNAL_URL; en otro lugar no hace nada."""
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if not url or not FIRST_HOUR <= local_now().hour < LAST_HOUR:
        return False
    try:
        return requests.get(f"{url}/health", timeout=30).ok
    except requests.RequestException as error:
        logger.warning("No se pudo mantener despierto: %s", type(error).__name__)
        return False


async def keep_awake_loop() -> None:
    while True:
        await asyncio.sleep(EVERY_SECONDS)
        await asyncio.to_thread(visit_self)
