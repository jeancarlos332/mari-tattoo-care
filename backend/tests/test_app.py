import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from pywebpush import WebPushException

from app import keep_awake, push
from app.calendar import local_now
from app.config import PUBLISHED_APP_URL, Settings, settings
from app.database import database_connection, initialize_database
from app.reminders import delete_old_photos, send_due_reminders
from app.self_test import run_self_test
from tests.conftest import MARI

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
KEYS = {"p256dh": "clave", "auth": "auth"}


def create(api, days_ago=0, **extra):
    """Registra un tatuaje; devuelve su id y las cabeceras del cliente."""
    moment = local_now().replace(hour=0, minute=1) - timedelta(days=days_ago)
    response = api.post(
        "/api/tattoo-sessions",
        headers=MARI,
        json={"client_name": "Ana", "tattooed_at": moment.isoformat(), **extra},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["session_id"], client_headers(data["access_url"])


def client_headers(url):
    return {"X-Follow-Up-Token": url.split("token=")[1]}


def upload(api, client, data=JPEG, observation=""):
    return api.put(
        "/api/follow-up/today",
        headers=client,
        files={"photo": ("foto.jpg", data, "image/jpeg")},
        data={"observation": observation},
    )


def subscribe(api, path, headers, device="d1"):
    response = api.post(
        path,
        headers=headers,
        json={"endpoint": f"https://fcm.googleapis.com/fcm/send/{device}", "keys": KEYS},
    )
    assert response.status_code == 204, response.text


def subscribe_mari(api):
    subscribe(api, "/api/tattoo-sessions/push-subscription", MARI, "mari")


def subscribe_client(api, client, device="d1"):
    subscribe(api, "/api/follow-up/push-subscription", client, device)


def at(hour, days=0):
    return local_now().replace(hour=hour, minute=0) + timedelta(days=days)


def notice(item):
    return json.loads(item["data"])["notification"]


def test_panel_requires_private_link(api):
    session_id, _ = create(api)
    for method, path in [
        ("GET", ""),
        ("POST", ""),
        ("GET", f"/{session_id}/access-link"),
        ("GET", f"/{session_id}/logs"),
        ("DELETE", f"/{session_id}"),
        ("POST", f"/{session_id}/review"),
        ("POST", "/push-subscription"),
    ]:
        for headers in ({}, {"X-Panel-Key": "otra"}):
            url = f"/api/tattoo-sessions{path}"
            assert api.request(method, url, headers=headers).status_code == 401


def test_photo_reaches_mari(api):
    session_id, client = create(api, days_ago=2)
    assert upload(api, client, observation="  Pica un poco ").status_code == 200

    logs = api.get(f"/api/tattoo-sessions/{session_id}/logs", headers=MARI).json()
    assert [(log["day_number"], log["observation"]) for log in logs] == [
        (3, "Pica un poco")
    ]
    photo = api.get(
        f"/api/tattoo-sessions/{session_id}/photos/{logs[0]['photo_id']}", headers=MARI
    )
    assert photo.content == JPEG
    assert photo.headers["content-type"] == "image/jpeg"


def test_second_photo_replaces_todays(api):
    _, client = create(api)
    upload(api, client)
    logs = upload(api, client, JPEG + b"nueva").json()["logs"]
    assert len(logs) == 1
    photo = api.get(f"/api/follow-up/photos/{logs[0]['photo_id']}", headers=client)
    assert photo.content.endswith(b"nueva")


def test_client_cannot_see_other_clients_photo(api):
    _, ana = create(api)
    _, luis = create(api)
    photo_id = upload(api, ana).json()["logs"][0]["photo_id"]
    assert api.get(f"/api/follow-up/photos/{photo_id}", headers=luis).status_code == 404


def test_rejects_bad_uploads(api):
    _, client = create(api)
    assert upload(api, client, b"<html>").status_code == 422
    assert upload(api, client, JPEG + b"0" * 5 * 1024 * 1024).status_code == 413
    _, finished = create(api, days_ago=30)
    assert upload(api, finished).status_code == 409


def test_rejects_future_date(api):
    moment = (local_now() + timedelta(days=1)).isoformat()
    response = api.post(
        "/api/tattoo-sessions",
        headers=MARI,
        json={"client_name": "Ana", "tattooed_at": moment},
    )
    assert response.status_code == 422


def test_link_is_stable_and_regenerating_revokes_it(api):
    session_id, client = create(api)
    path = f"/api/tattoo-sessions/{session_id}/access-link"
    assert client_headers(api.get(path, headers=MARI).json()["access_url"]) == client

    subscribe_client(api, client)
    new = client_headers(api.post(f"{path}/regenerate", headers=MARI).json()["access_url"])
    assert api.get("/api/follow-up", headers=client).status_code == 404
    assert api.get("/api/follow-up", headers=new).status_code == 200
    with database_connection() as connection:
        assert not connection.execute("SELECT 1 FROM push_subscriptions").fetchall()


def test_delete_removes_everything(api):
    session_id, client = create(api)
    upload(api, client)
    url = f"/api/tattoo-sessions/{session_id}"
    assert api.delete(url, headers=MARI).status_code == 204
    with database_connection() as connection:
        for table in ("clients", "tattoo_sessions", "daily_logs", "photos"):
            assert not connection.execute(f"SELECT 1 FROM {table}").fetchall()


def test_client_reminder_once_a_day_with_link(api, pushes):
    _, client = create(api, days_ago=1)
    subscribe_client(api, client)

    assert send_due_reminders(at(8)) == 0
    assert send_due_reminders(at(10)) == 1
    assert send_due_reminders(at(11)) == 0
    assert send_due_reminders(at(22, days=1)) == 0
    assert send_due_reminders(at(10, days=1)) == 1

    assert pushes[0]["headers"] == {"Urgency": "high"}
    assert notice(pushes[0])["renotify"] is True
    url = notice(pushes[0])["data"]["onActionClick"]["default"]["url"]
    assert client_headers(url) == client


def test_no_client_reminder_after_photo_or_end(api, pushes):
    _, client = create(api, days_ago=1)
    subscribe_client(api, client)
    upload(api, client)
    _, finished = create(api, days_ago=30)
    subscribe_client(api, finished, "d2")
    assert send_due_reminders(at(10)) == 0


def test_mari_is_told_on_day_three_and_four(api, pushes):
    create(api, days_ago=0)
    subscribe_mari(api)
    assert [send_due_reminders(at(9, days=day)) for day in range(7)] == [
        0, 0, 0, 1, 1, 0, 0,
    ]
    assert notice(pushes[0])["title"] == "Revisa el tatuaje de Ana"


def test_review_stops_mari_reminder(api, pushes):
    session_id, _ = create(api, days_ago=3)
    subscribe_mari(api)
    assert send_due_reminders(at(9)) == 1
    api.post(f"/api/tattoo-sessions/{session_id}/review", headers=MARI)
    assert send_due_reminders(at(9, days=1)) == 0
    item = api.get("/api/tattoo-sessions", headers=MARI).json()[0]
    assert item["review_due"] is False


def test_repeating_review(api, pushes, monkeypatch):
    monkeypatch.setattr(settings, "review_repeat", True)
    session_id, _ = create(api, days_ago=3)
    subscribe_mari(api)
    assert send_due_reminders(at(9)) == 1
    api.post(f"/api/tattoo-sessions/{session_id}/review", headers=MARI)
    assert [send_due_reminders(at(9, days=day)) for day in range(1, 7)] == [
        0, 0, 1, 1, 0, 0,
    ]


def test_undelivered_reminder_is_retried(api, pushes):
    _, client = create(api, days_ago=1)
    assert send_due_reminders(at(10)) == 0
    subscribe_client(api, client)
    assert send_due_reminders(at(11)) == 1


def test_dead_subscription_is_removed(api, monkeypatch):
    def gone(**_):
        raise WebPushException("gone", response=SimpleNamespace(status_code=410, text=""))

    monkeypatch.setattr(push, "webpush", gone)
    subscribe_mari(api)
    url = "/api/tattoo-sessions/test-notification"
    assert api.post(url, headers=MARI).status_code == 409
    with database_connection() as connection:
        assert not connection.execute("SELECT 1 FROM push_subscriptions").fetchall()


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/x",
        "https://localhost/x",
        "https://fcm.googleapis.com.malo.com/x",
        "https://fcm.googleapis.com:8000/x",
    ],
)
def test_rejects_unknown_push_servers(api, endpoint):
    response = api.post(
        "/api/tattoo-sessions/push-subscription",
        headers=MARI,
        json={"endpoint": endpoint, "keys": KEYS},
    )
    assert response.status_code == 422


def test_installed_app_opens_private_link(api):
    data = api.get("/api/manifest", params={"token": "abc"}).json()
    assert data["start_url"] == "https://app.test/seguimiento?token=abc"
    data = api.get("/api/manifest", params={"clave": "xyz"}).json()
    assert data["start_url"] == "https://app.test/mari?clave=xyz"


def test_published_app_can_call_the_api(api):
    def allowed(origin):
        response = api.options(
            "/api/follow-up/today",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "x-follow-up-token",
            },
        )
        return response.headers.get("access-control-allow-origin") == origin

    assert allowed("https://app.test")
    assert not allowed("https://otra.test")


def test_app_url_setting(monkeypatch):
    def url(value=None):
        monkeypatch.delenv("FRONTEND_BASE_URL", raising=False)
        if value is not None:
            monkeypatch.setenv("FRONTEND_BASE_URL", value)
        return Settings(_env_file=None).frontend_base_url

    monkeypatch.delenv("RENDER", raising=False)
    assert url() == "http://localhost:4200"
    assert url(" https://otra.vercel.app/ ") == "https://otra.vercel.app"
    with pytest.raises(ValueError):
        url("htppppp")

    monkeypatch.setenv("RENDER", "true")
    assert url() == PUBLISHED_APP_URL
    assert url("http://localhost:4200") == PUBLISHED_APP_URL
    assert url("https://otra.vercel.app") == "https://otra.vercel.app"


def test_self_test_reports_problems_and_leaves_no_data(api):
    assert run_self_test() == "ok"
    with database_connection() as connection:
        assert not connection.execute("SELECT 1 FROM clients").fetchall()
        connection.execute("ALTER TABLE photos RENAME COLUMN data TO data_x")
    try:
        assert run_self_test().startswith("42703")
    finally:
        with database_connection() as connection:
            connection.execute("ALTER TABLE photos RENAME COLUMN data_x TO data")


def test_repairs_old_tables_without_rules(api):
    with database_connection() as connection:
        for table, rule in (
            ("daily_logs", "daily_logs_session_id_day_number_key"),
            ("daily_logs", "daily_logs_session_id_fkey"),
            ("photos", "photos_daily_log_id_fkey"),
            ("access_tokens", "access_tokens_session_id_fkey"),
        ):
            connection.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {rule}")
        connection.execute("DROP INDEX daily_logs_session_day_idx")
        connection.execute(
            """
            ALTER TABLE daily_logs ADD CONSTRAINT daily_logs_session_id_fkey
            FOREIGN KEY (session_id) REFERENCES tattoo_sessions(id)
            """
        )
    assert run_self_test().startswith("42P10")

    initialize_database()
    assert run_self_test() == "ok"
    session_id, client = create(api)
    assert upload(api, client).status_code == 200
    assert upload(api, client).status_code == 200
    url = f"/api/tattoo-sessions/{session_id}"
    assert api.delete(url, headers=MARI).status_code == 204
    with database_connection() as connection:
        for table in ("daily_logs", "photos", "access_tokens"):
            assert not connection.execute(f"SELECT 1 FROM {table}").fetchall()


def test_keeps_awake_only_by_day_on_render(monkeypatch):
    visited = []
    monkeypatch.setattr(
        keep_awake.requests,
        "get",
        lambda url, timeout: visited.append(url) or SimpleNamespace(ok=True),
    )
    monkeypatch.setattr(keep_awake, "local_now", lambda: at(12))
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert not keep_awake.visit_self()

    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://api.test")
    assert keep_awake.visit_self()
    monkeypatch.setattr(keep_awake, "local_now", lambda: at(23))
    assert not keep_awake.visit_self()
    assert visited == ["https://api.test/health"]


def test_review_message_reaches_client(api, pushes):
    session_id, client = create(api)
    review = f"/api/tattoo-sessions/{session_id}/review"

    def send(text):
        response = api.post(review, headers=MARI, json={"message": text})
        assert response.status_code == 200, response.text
        return response.json()["client_notified"]

    assert send("   ") is None
    assert send("Va muy bien") is False
    subscribe_client(api, client)
    assert send("x" * 1000) is True
    assert len(notice(pushes[0])["body"]) == 200
    url = notice(pushes[0])["data"]["onActionClick"]["default"]["url"]
    assert client_headers(url) == client

    messages = api.get("/api/follow-up", headers=client).json()["messages"]
    assert [message["body"] for message in messages] == ["x" * 1000, "Va muy bien"]
    sent = api.get(f"/api/tattoo-sessions/{session_id}/messages", headers=MARI)
    assert sent.json() == messages

    _, other = create(api)
    assert api.get("/api/follow-up", headers=other).json()["messages"] == []
    assert api.post(review, headers=client, json={"message": "a"}).status_code == 401
    too_long = {"message": "x" * 1001}
    assert api.post(review, headers=MARI, json=too_long).status_code == 422


def test_client_problem_alerts_mari(api, pushes):
    session_id, client = create(api)

    def report(text="Me duele mucho"):
        return api.post("/api/follow-up/alert", headers=client, json={"message": text})

    def needs_attention():
        items = api.get("/api/tattoo-sessions", headers=MARI).json()
        return items[0]["needs_attention"]

    assert report("  ").status_code == 422
    assert report().json()["mari_notified"] is False
    # El primero llega en cuanto Mari activa un dispositivo, y no se repite.
    subscribe_mari(api)
    assert len(pushes) == 1
    assert report("Sigue igual").json()["mari_notified"] is True
    assert [notice(item)["body"] for item in pushes] == ["Me duele mucho", "Sigue igual"]
    health = api.get("/health/database").json()
    assert health["mari_devices"] == 1 and health["last_push"]["delivered"] == 1
    assert notice(pushes[0])["title"] == "Ana: algo no va bien"
    url = notice(pushes[0])["data"]["onActionClick"]["default"]["url"]
    assert url.endswith(f"&sesion={session_id}")
    assert needs_attention()

    api.post(f"/api/tattoo-sessions/{session_id}/review", headers=MARI)
    assert not needs_attention()
    alerts = api.get("/api/follow-up", headers=client).json()["alerts"]
    assert len(alerts) == 2 and all(alert["resolved_at"] for alert in alerts)

    assert [report().status_code for _ in range(4)] == [200, 200, 200, 429]
    wrong = api.post("/api/follow-up/alert", json={"message": "hola"})
    assert wrong.status_code == 404


def age(session_id, days):
    """Simula que pasaron `days` días desde el tatuaje y el registro."""
    with database_connection() as connection:
        connection.execute(
            "UPDATE tattoo_sessions SET tattooed_at = tattooed_at - %s * INTERVAL '1 day'"
            " WHERE id = %s",
            (days, session_id),
        )
        connection.execute(
            "UPDATE access_tokens SET expires_at = expires_at - %s * INTERVAL '1 day'"
            " WHERE session_id = %s",
            (days, session_id),
        )


def test_client_keeps_access_after_the_end(api, pushes):
    session_id, client = create(api)
    upload(api, client)
    subscribe_client(api, client)

    age(session_id, 30)
    data = api.get("/api/follow-up", headers=client).json()
    assert data["finished"] and data["logs"][0]["photo_id"]
    assert data["photos_until"] == (at(12).date() + timedelta(days=15)).isoformat()
    assert [send_due_reminders(at(10, days=day)) for day in range(4)] == [1, 0, 0, 0]
    assert notice(pushes[0])["title"] == "¡Completaste tu seguimiento!"

    age(session_id, 14)
    assert api.get("/api/follow-up", headers=client).status_code == 200
    age(session_id, 2)
    assert api.get("/api/follow-up", headers=client).status_code == 404


def test_old_photos_are_deleted_but_not_the_notes(api):
    session_id, client = create(api)
    upload(api, client, observation="Bien")
    _, other = create(api)
    upload(api, other)
    age(session_id, 59)
    assert delete_old_photos(at(12).date()) == 0
    assert delete_old_photos(at(12, days=1).date()) == 1
    logs = api.get(f"/api/tattoo-sessions/{session_id}/logs", headers=MARI).json()
    assert [(log["photo_id"], log["observation"]) for log in logs] == [(None, "Bien")]
    assert api.get("/api/follow-up", headers=other).json()["logs"][0]["photo_id"]
