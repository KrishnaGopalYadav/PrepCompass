import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
from app.notifications import (
    ensure_notifications_schema, get_preferences, save_preferences,
    enqueue_notification, list_notifications, mark_read, process_delivery_queue,
)


def setup_db(tmp_path):
    path = str(tmp_path / "notifications.db")
    with db.connect(path) as conn:
        conn.execute("""CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,email TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,created_at TEXT NOT NULL)""")
        conn.execute("INSERT INTO users(email,display_name,created_at) VALUES(?,?,?)",
                     ("student@example.test","Student","2026-12-01T00:00:00+00:00"))
    ensure_notifications_schema(path)
    return path


def test_preferences_default_to_opt_in_off_and_round_trip(tmp_path):
    path=setup_db(tmp_path)
    prefs=get_preferences(path,1)
    assert not any(prefs["channels"].values())
    saved=save_preferences(path,1,{"channels":{"email":True,"sms":True,"unknown":True},
        "exam_ids":["upsc_cse","not-real"],"deadline_reminders":[30,7,1],
        "quiet_start":"21:30","quiet_end":"06:30","weekly_digest":False})
    assert saved["channels"] == {"email":True,"sms":True,"whatsapp":False,"push":False}
    assert saved["exam_ids"] == ["upsc_cse"]
    assert saved["deadline_reminders"] == [30,7,1]
    assert saved["weekly_digest"] is False


def test_notification_is_deduplicated_and_read_is_user_scoped(tmp_path):
    path=setup_db(tmp_path)
    first=enqueue_notification(path,1,"exam","Application opens","Official notice","exam:notice:1")
    second=enqueue_notification(path,1,"exam","Application opens","Official notice","exam:notice:1")
    assert first == second
    assert len(list_notifications(path,1)) == 1
    assert mark_read(path,1,first)
    assert list_notifications(path,1,unread_only=True) == []
    assert not mark_read(path,2,first)


def test_delivery_queue_retries_provider_failures(tmp_path):
    path=setup_db(tmp_path)
    save_preferences(path,1,{"channels":{"email":True}})
    notification_id=enqueue_notification(path,1,"progress","Weekly report","Your week","weekly:2026-12-01")
    result=process_delivery_queue(path,sender_overrides={"email":lambda *_: (_ for _ in ()).throw(RuntimeError("mail down"))})
    assert result["failed"] == 1
    with db.connect(path) as conn:
        row=conn.execute("SELECT status,attempt_count,last_error FROM notification_deliveries WHERE notification_id=?",
                         (notification_id,)).fetchone()
    assert row["status"] == "retry"
    assert row["attempt_count"] == 1
    assert "mail down" in row["last_error"]


def test_delivery_queue_marks_success(tmp_path):
    path=setup_db(tmp_path)
    save_preferences(path,1,{"channels":{"email":True}})
    enqueue_notification(path,1,"exam","Deadline","Tomorrow","deadline:1")
    sent=[]
    result=process_delivery_queue(path,sender_overrides={"email":lambda to,title,body: sent.append((to,title,body))})
    assert result["sent"] == 1
    assert sent == [("student@example.test","Deadline","Tomorrow")]
