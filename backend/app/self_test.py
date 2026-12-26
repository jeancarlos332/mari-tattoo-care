"""Comprueba al arrancar que la base de datos permite guardar fotos."""

import logging

import psycopg

from app.config import settings
from app.database import database_connection
from app.logs import delete_session_data, list_logs, save_log

logger = logging.getLogger("uvicorn.error")

result = "pendiente"


def run_self_test() -> str:
    """Guarda una foto de prueba y deshace todo: no deja ningún dato."""
    global result
    try:
        with database_connection() as connection:
            client = connection.execute(
                "INSERT INTO clients (name) VALUES ('Autoprueba') RETURNING id"
            ).fetchone()
            session = connection.execute(
                """
                INSERT INTO tattoo_sessions (artist_id, client_id)
                VALUES (%s, %s) RETURNING id
                """,
                (settings.artist_id, client["id"]),
            ).fetchone()
            for _ in range(2):
                save_log(
                    connection, session["id"], 1, "prueba", "image/jpeg", b"0" * 400_000
                )
            list_logs(connection, session["id"])
            delete_session_data(connection, session["id"])
            connection.rollback()
        result = "ok"
    except psycopg.Error as error:
        # Código y mensaje de PostgreSQL: describen la estructura, no los datos.
        result = f"{error.sqlstate or type(error).__name__}: {error.diag.message_primary}"
        logger.exception("La base de datos no permite guardar fotos")
    return result
