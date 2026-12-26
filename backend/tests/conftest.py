"""Las pruebas borran los datos: usan solo la base de TEST_DATABASE_URL."""

import os

import pytest

test_database = os.environ.get("TEST_DATABASE_URL")
if not test_database:
    pytest.exit("Define TEST_DATABASE_URL con una base de datos vacía.", returncode=2)

os.environ.update(
    DATABASE_URL=test_database,
    TOKEN_ENCRYPTION_KEY="MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",
    MARI_PANEL_KEY="clave-de-prueba-de-mari-123456",
    VAPID_PRIVATE_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8",
    VAPID_SUBJECT="mailto:pruebas@example.com",
    FRONTEND_BASE_URL="https://app.test",
    TIMEZONE="America/Bogota",
    CLIENT_REMINDER_HOUR="10",
    MARI_REMINDER_HOUR="9",
    REVIEW_AFTER_DAYS="3",
    REVIEW_REPEAT="false",
)

from fastapi.testclient import TestClient  # noqa: E402

from app import push  # noqa: E402
from app.database import database_connection, initialize_database  # noqa: E402
from app.main import app  # noqa: E402

MARI = {"X-Panel-Key": "clave-de-prueba-de-mari-123456"}


@pytest.fixture
def api():
    initialize_database()
    with database_connection() as connection:
        connection.execute(
            """
            TRUNCATE clients, tattoo_sessions, daily_logs, photos,
                     access_tokens, push_subscriptions, sent_reminders,
                     mari_messages, client_alerts
            """
        )
    # Sin `with`: no arranca el programador de recordatorios.
    return TestClient(app)


@pytest.fixture
def pushes(monkeypatch):
    """Sustituye el envío real y guarda lo que se habría enviado."""
    sent = []
    monkeypatch.setattr(push, "webpush", lambda **kwargs: sent.append(kwargs))
    return sent
