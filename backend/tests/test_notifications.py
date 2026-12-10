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
    saved=save_preferences(path,1,{"channels":{"email":True,"unknown":True},
        "exam_ids":["upsc_cse","not-real"],"deadline_reminders":[30,7,1],
        "quiet_start":"21:30","quiet_end":"06:30","weekly_digest":False})
    assert saved["channels"] == {"email":True,"sms":False,"whatsapp":False,"push":False}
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
    save_preferences(path,1,{"channels":{"email":True},"quiet_start":"00:00","quiet_end":"00:00"})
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
    save_preferences(path,1,{"channels":{"email":True},"quiet_start":"00:00","quiet_end":"00:00"})
    enqueue_notification(path,1,"exam","Deadline","Tomorrow","deadline:1")
    sent=[]
    result=process_delivery_queue(path,sender_overrides={"email":lambda to,title,body: sent.append((to,title,body))})
    assert result["sent"] == 1
    assert sent == [("student@example.test","Deadline","Tomorrow")]


def test_weekly_progress_report_waits_until_week_end_and_is_deduplicated(tmp_path):
    from datetime import datetime, timezone
    from app.notifications import run_weekly_progress_notifications
    path=setup_db(tmp_path)
    with db.connect(path) as conn:
        conn.execute("""CREATE TABLE planner_profiles (
            user_id INTEGER PRIMARY KEY,daily_hours REAL,selected_days TEXT)""")
        conn.execute("""CREATE TABLE study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,subject TEXT,
            duration_minutes INTEGER,studied_on TEXT)""")
        conn.execute("INSERT INTO planner_profiles VALUES(1,2.0,'[0,1,2,3,4,5]')")
        conn.execute("INSERT INTO study_sessions(user_id,subject,duration_minutes,studied_on) VALUES(1,'Polity',90,'2026-11-30')")
        conn.execute("INSERT INTO study_sessions(user_id,subject,duration_minutes,studied_on) VALUES(1,'History',60,'2026-12-01')")
    before=run_weekly_progress_notifications(path,datetime(2026,12,5,21,0,tzinfo=timezone.utc))
    assert before["status"] == "not_due"
    sunday=run_weekly_progress_notifications(path,datetime(2026,12,6,20,30,tzinfo=timezone.utc))
    assert sunday["reports_queued"] == 1
    again=run_weekly_progress_notifications(path,datetime(2026,12,6,21,0,tzinfo=timezone.utc))
    assert again["reports_queued"] == 1
    assert len(list_notifications(path,1)) == 1
    assert "150 of 720 planned minutes" in list_notifications(path,1)[0]["body"]


def test_unavailable_channels_cannot_be_enabled_before_verification(tmp_path):
    import pytest
    from app.notifications import save_preferences
    path=setup_db(tmp_path)
    with pytest.raises(ValueError,match="phone verification"):
        save_preferences(path,1,{"channels":{"whatsapp":True}})


def test_quiet_hours_defer_non_urgent_delivery():
    from datetime import datetime, timezone
    from app.notifications import _quiet_until
    prefs={"quiet_start":"22:00","quiet_end":"07:00"}
    current=datetime(2026,12,1,18,0,tzinfo=timezone.utc)  # 23:30 in India
    deferred=_quiet_until(prefs,current)
    assert deferred == "2026-12-02T01:30:00+00:00"
    daytime=datetime(2026,12,1,6,0,tzinfo=timezone.utc)  # 11:30 in India
    assert _quiet_until(prefs,daytime) is None


def test_queued_delivery_is_cancelled_after_user_opts_out(tmp_path):
    from app.notifications import save_preferences
    path=setup_db(tmp_path)
    save_preferences(path,1,{"channels":{"email":True},"quiet_start":"00:00","quiet_end":"00:00"})
    notification_id=enqueue_notification(path,1,"progress","Update","Body","optout-event")
    save_preferences(path,1,{"channels":{"email":False}})
    sent=[]
    result=process_delivery_queue(path,sender_overrides={"email":lambda *args:sent.append(args)})
    assert result["skipped"] == 1
    assert sent == []
    with db.connect(path) as conn:
        row=conn.execute("SELECT status FROM notification_deliveries WHERE notification_id=?",(notification_id,)).fetchone()
    assert row[0] == "cancelled"


def test_pausing_external_delivery_keeps_in_app_notification(tmp_path):
    from app.notifications import save_preferences
    path=setup_db(tmp_path)
    save_preferences(path,1,{"channels":{"email":True},"paused":True})
    enqueue_notification(path,1,"progress","Paused","Still in app","paused-event")
    assert len(list_notifications(path,1)) == 1
    with db.connect(path) as conn:
        count=conn.execute("SELECT COUNT(*) FROM notification_deliveries").fetchone()[0]
    assert count == 0


def test_daily_and_monthly_reports_are_scheduled_and_deduplicated(tmp_path):
    from datetime import datetime, timezone, timedelta
    from app.notifications import run_daily_and_monthly_progress_notifications
    path=setup_db(tmp_path)
    with db.connect(path) as conn:
        conn.execute("""CREATE TABLE planner_profiles (
            user_id INTEGER PRIMARY KEY,daily_hours REAL,selected_days TEXT)""")
        conn.execute("""CREATE TABLE study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,subject TEXT,
            duration_minutes INTEGER,studied_on TEXT)""")
        conn.execute("INSERT INTO planner_profiles VALUES(1,2.0,'[0,1,2,3,4,5,6]')")
        conn.execute("INSERT INTO study_sessions(user_id,subject,duration_minutes,studied_on) VALUES(1,'Polity',120,'2026-12-31')")
    save_preferences(path,1,{"daily_digest":True,"monthly_digest":True})
    before=run_daily_and_monthly_progress_notifications(path,datetime(2026,12,31,19,0,tzinfo=timezone(timedelta(hours=5,minutes=30))))
    assert before["status"] == "not_due"
    due=run_daily_and_monthly_progress_notifications(path,datetime(2026,12,31,20,30,tzinfo=timezone(timedelta(hours=5,minutes=30))))
    assert due == {"status":"completed","daily_queued":1,"monthly_queued":1}
    run_daily_and_monthly_progress_notifications(path,datetime(2026,12,31,21,0,tzinfo=timezone(timedelta(hours=5,minutes=30))))
    items=list_notifications(path,1)
    assert len(items) == 2
    assert {item["title"] for item in items} == {"Your daily preparation summary","Your monthly preparation report"}


def test_phone_verification_enables_only_consented_messaging_channels(tmp_path,monkeypatch):
    import re
    from app.notifications import request_phone_verification,verify_phone_number,get_notification_contact
    monkeypatch.setenv("NOTIFICATION_OTP_SECRET","test-secret-that-is-at-least-32-characters-long")
    sent=[]
    monkeypatch.setattr("app.notifications._send_sms",lambda phone,body:sent.append((phone,body)))
    path=setup_db(tmp_path)
    result=request_phone_verification(path,1,"+919876543210",True,True)
    assert result["status"] == "sent"
    assert sent[0][0] == "+919876543210"
    code=re.search(r"code is (\d{6})",sent[0][1]).group(1)
    contact=verify_phone_number(path,1,code)
    assert contact["phone_verified_at"]
    assert contact["consent_sms"] and contact["consent_whatsapp"]
    saved=save_preferences(path,1,{"channels":{"sms":True,"whatsapp":True}})
    assert saved["channels"]["sms"] and saved["channels"]["whatsapp"]
    assert get_notification_contact(path,1)["phone_e164"] == "+919876543210"


def test_phone_verification_rejects_bad_code_and_persists_attempt(tmp_path,monkeypatch):
    from app.notifications import request_phone_verification,verify_phone_number
    import pytest
    monkeypatch.setenv("NOTIFICATION_OTP_SECRET","test-secret-that-is-at-least-32-characters-long")
    monkeypatch.setattr("app.notifications._send_sms",lambda *_:None)
    path=setup_db(tmp_path)
    request_phone_verification(path,1,"+919876543210",True,False)
    with pytest.raises(ValueError,match="Incorrect"):
        verify_phone_number(path,1,"000000")
    with db.connect(path) as conn:
        attempts=conn.execute("SELECT verification_attempts FROM notification_contacts WHERE user_id=1").fetchone()[0]
    assert attempts == 1


def test_messaging_delivery_uses_verified_contact_and_channel_consent(tmp_path,monkeypatch):
    import re
    from app.notifications import request_phone_verification,verify_phone_number
    monkeypatch.setenv("NOTIFICATION_OTP_SECRET","test-secret-that-is-at-least-32-characters-long")
    otp_sms=[]
    monkeypatch.setattr("app.notifications._send_sms",lambda phone,body:otp_sms.append((phone,body)))
    path=setup_db(tmp_path)
    request_phone_verification(path,1,"+919876543210",True,True)
    code=re.search(r"code is (\d{6})",otp_sms[0][1]).group(1)
    verify_phone_number(path,1,code)
    save_preferences(path,1,{"channels":{"sms":True,"whatsapp":True},"quiet_start":"00:00","quiet_end":"00:00"})
    enqueue_notification(path,1,"exam","Notice","A verified exam update","verified-channel-event")
    sent=[]
    result=process_delivery_queue(path,sender_overrides={
        "sms":lambda phone,body:sent.append(("sms",phone,body)),
        "whatsapp":lambda phone,title,body:sent.append(("whatsapp",phone,title,body)),
    })
    assert result["sent"] == 2
    assert {entry[0] for entry in sent} == {"sms","whatsapp"}
    assert all(entry[1] == "+919876543210" for entry in sent)


def test_browser_push_subscription_is_required_before_opt_in(tmp_path):
    import pytest
    from app.notifications import save_push_subscription,remove_push_subscription
    path=setup_db(tmp_path)
    with pytest.raises(ValueError,match="Subscribe this browser"):
        save_preferences(path,1,{"channels":{"push":True}})
    subscription={"endpoint":"https://fcm.googleapis.com/fcm/send/test-token",
        "keys":{"p256dh":"test-p256dh","auth":"test-auth"}}
    assert save_push_subscription(path,1,subscription)["status"] == "subscribed"
    assert save_preferences(path,1,{"channels":{"push":True}})["channels"]["push"]
    assert remove_push_subscription(path,1,subscription["endpoint"])
    with pytest.raises(ValueError,match="Subscribe this browser"):
        save_preferences(path,1,{"channels":{"push":True}})


def test_browser_push_endpoint_cannot_be_reassigned_to_another_user(tmp_path):
    import pytest
    from app.notifications import save_push_subscription
    path=setup_db(tmp_path)
    with db.connect(path) as conn:
        conn.execute("INSERT INTO users(email,display_name,created_at) VALUES(?,?,?)",
                     ("second@example.test","Second","2026-12-01T00:00:00+00:00"))
    subscription={"endpoint":"https://fcm.googleapis.com/fcm/send/unique-token",
        "keys":{"p256dh":"test-p256dh","auth":"test-auth"}}
    save_push_subscription(path,1,subscription)
    with pytest.raises(ValueError,match="another account"):
        save_push_subscription(path,2,subscription)


def test_browser_push_delivery_uses_vapid_and_registered_subscriptions(tmp_path,monkeypatch):
    import sys
    import types
    from app.notifications import save_push_subscription
    path=setup_db(tmp_path)
    save_push_subscription(path,1,{"endpoint":"https://fcm.googleapis.com/fcm/send/push-test",
        "keys":{"p256dh":"p256dh","auth":"auth"}})
    save_preferences(path,1,{"channels":{"push":True},"quiet_start":"00:00","quiet_end":"00:00"})
    enqueue_notification(path,1,"exam","Official notice","Open the source","push-delivery")
    calls=[]
    module=types.ModuleType("pywebpush")
    module.webpush=lambda **kwargs:calls.append(kwargs)
    module.WebPushException=Exception
    monkeypatch.setitem(sys.modules,"pywebpush",module)
    monkeypatch.setenv("VAPID_PRIVATE_KEY","test-vapid-private-key")
    monkeypatch.setenv("VAPID_SUBJECT","mailto:test@example.com")
    result=process_delivery_queue(path)
    assert result["sent"] == 1
    assert calls[0]["subscription_info"]["endpoint"].startswith("https://fcm.googleapis.com/")
    assert '"title": "Official notice"' in calls[0]["data"]


def test_weekly_ai_coach_uses_only_supplied_free_provider_metrics(monkeypatch):
    import asyncio
    from app.notifications import _generate_weekly_coach_summary
    async def fake_generate_json(**kwargs):
        assert kwargs["input_data"]["actual_minutes"] == 240
        return {"summary":"Keep the consistent study rhythm.","strengths":["Regular study log"],
                "weak_topics":["Modern history"],"next_week_actions":["Revise Modern history"]}
    monkeypatch.setattr("app.ai_provider.generate_json",fake_generate_json)
    result=_generate_weekly_coach_summary({"actual_minutes":240})
    assert result["summary"] == "Keep the consistent study rhythm."
    assert result["weak_topics"] == ["Modern history"]


def test_withdrawing_messaging_consent_disables_channels_and_cancels_queue(tmp_path,monkeypatch):
    import re
    from app.notifications import request_phone_verification,verify_phone_number,update_notification_contact_consent
    monkeypatch.setenv("NOTIFICATION_OTP_SECRET","test-secret-that-is-at-least-32-characters-long")
    sent=[]
    monkeypatch.setattr("app.notifications._send_sms",lambda phone,body:sent.append(body))
    path=setup_db(tmp_path)
    request_phone_verification(path,1,"+919876543210",True,True)
    code=re.search(r"code is (\d{6})",sent[0]).group(1)
    verify_phone_number(path,1,code)
    save_preferences(path,1,{"channels":{"sms":True,"whatsapp":True}})
    enqueue_notification(path,1,"exam","Queued","Pending","consent-withdrawal")
    updated=update_notification_contact_consent(path,1,False,False)
    assert not updated["consent_sms"] and not updated["consent_whatsapp"]
    prefs=get_preferences(path,1)
    assert not prefs["channels"]["sms"] and not prefs["channels"]["whatsapp"]
    with db.connect(path) as conn:
        statuses=conn.execute("SELECT status FROM notification_deliveries ORDER BY channel").fetchall()
    assert all(row[0] == "cancelled" for row in statuses)
