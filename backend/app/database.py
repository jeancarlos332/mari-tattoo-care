import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from app.config import settings


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS artists (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(150) NOT NULL,
        email VARCHAR(255) UNIQUE NOT NULL,
        password_hash TEXT,
        active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clients (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(30),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tattoo_sessions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        artist_id UUID NOT NULL REFERENCES artists(id),
        client_id UUID NOT NULL REFERENCES clients(id),
        tattoo_description TEXT,
        tattooed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        follow_up_days INTEGER NOT NULL DEFAULT 30
            CHECK (follow_up_days BETWEEN 1 AND 365),
        active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_logs (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        session_id UUID NOT NULL
            REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        day_number INTEGER NOT NULL CHECK (day_number BETWEEN 1 AND 365),
        observation VARCHAR(1000),
        recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (session_id, day_number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS photos (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        daily_log_id UUID NOT NULL
            REFERENCES daily_logs(id) ON DELETE CASCADE,
        storage_key TEXT NOT NULL UNIQUE,
        content_type VARCHAR(100) NOT NULL,
        size_bytes BIGINT NOT NULL CHECK (size_bytes > 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS access_tokens (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        session_id UUID NOT NULL
            REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        token_encrypted TEXT,
        expires_at TIMESTAMPTZ NOT NULL,
        revoked_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS push_subscriptions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        -- NULL: dispositivo de Mari. Con valor: dispositivo del cliente.
        session_id UUID REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        endpoint TEXT NOT NULL,
        p256dh TEXT NOT NULL,
        auth TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS push_subscriptions_device_idx
    ON push_subscriptions (COALESCE(session_id::text, 'mari'), endpoint)
    """,
    """
    CREATE TABLE IF NOT EXISTS sent_reminders (
        session_id UUID NOT NULL
            REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        kind VARCHAR(20) NOT NULL,
        sent_on DATE NOT NULL,
        PRIMARY KEY (session_id, kind, sent_on)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mari_messages (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        session_id UUID NOT NULL
            REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        body VARCHAR(1000) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS mari_messages_session_idx
    ON mari_messages (session_id, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS client_alerts (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        session_id UUID NOT NULL
            REFERENCES tattoo_sessions(id) ON DELETE CASCADE,
        body VARCHAR(1000) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        -- NULL: Mari aún no la ha atendido.
        resolved_at TIMESTAMPTZ
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS client_alerts_session_idx
    ON client_alerts (session_id, created_at)
    """,
    "ALTER TABLE client_alerts ADD COLUMN IF NOT EXISTS notified_at TIMESTAMPTZ",
    "ALTER TABLE access_tokens ADD COLUMN IF NOT EXISTS token_encrypted TEXT",
    "ALTER TABLE photos ADD COLUMN IF NOT EXISTS data BYTEA",
    "ALTER TABLE tattoo_sessions ADD COLUMN IF NOT EXISTS last_reviewed_at TIMESTAMPTZ",
    # Hay bases antiguas cuya tabla se creó sin esta regla.
    """
    CREATE UNIQUE INDEX IF NOT EXISTS daily_logs_session_day_idx
    ON daily_logs (session_id, day_number)
    """,
    "CREATE INDEX IF NOT EXISTS photos_daily_log_idx ON photos (daily_log_id)",
    "CREATE INDEX IF NOT EXISTS access_tokens_session_idx ON access_tokens (session_id)",
]


def database_connection() -> psycopg.Connection:
    """Conexión con filas como diccionario. Confirma al salir del `with`."""
    options = conninfo_to_dict(settings.database_url)
    local = options.get("host", "localhost") in ("localhost", "127.0.0.1")
    options.setdefault("sslmode", "prefer" if local else "require")
    options["channel_binding"] = "disable"
    options.setdefault("connect_timeout", 10)

    return psycopg.connect(**options, row_factory=dict_row)


def check_database_connection() -> bool:
    with database_connection() as connection:
        return connection.execute("SELECT 1 AS ok").fetchone() == {"ok": 1}


def initialize_database() -> None:
    """Crea o actualiza las tablas y registra a Mari. Se puede repetir."""
    with database_connection() as connection:
        # Evita que dos procesos creen las tablas a la vez.
        connection.execute("SELECT pg_advisory_xact_lock(7265001)")

        for statement in SCHEMA_STATEMENTS:
            connection.execute(statement)

        connection.execute(
            """
            INSERT INTO artists (id, name, email)
            VALUES (%s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (settings.artist_id, settings.artist_name, settings.artist_email),
        )
