"""User notification preferences, in-app inbox and reliable channel delivery.

External delivery is opt-in and disabled unless a provider is configured. In-app
notifications are persisted independently of email/SMS/WhatsApp provider status.
"""
from __future__ import annotations

import json
import hashlib
import asyncio
import hmac
import re
import secrets
import os
import smtplib
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import quote

import httpx
from app import db

CHANNELS = {"email", "sms", "whatsapp", "push"}
DEFAULT_CHANNELS = {"email": False, "sms": False, "whatsapp": False, "push": False}
DATABASE = os.getenv("DATABASE_URL") or os.getenv("DATABASE_PATH", "data/prepcompass.db")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _connect_rows(database_path):
    conn = db.connect(database_path)
    conn.row_factory = db.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_notifications_schema(database_path=DATABASE):
    with _connect_rows(database_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS notification_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            channels_json TEXT NOT NULL DEFAULT '{"email":false,"sms":false,"whatsapp":false,"push":false}',
            exam_ids_json TEXT NOT NULL DEFAULT '[]',
            daily_digest INTEGER NOT NULL DEFAULT 0,
            weekly_digest INTEGER NOT NULL DEFAULT 1,
            monthly_digest INTEGER NOT NULL DEFAULT 1,
            quiet_start TEXT NOT NULL DEFAULT '22:00',
            quiet_end TEXT NOT NULL DEFAULT '07:00',
            deadline_reminders_json TEXT NOT NULL DEFAULT '[30,14,7,3,1]',
            paused INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )""")
        preference_columns = {row["name"] for row in conn.execute("PRAGMA table_info(notification_preferences)").fetchall()}
        if "paused" not in preference_columns:
            conn.execute("ALTER TABLE notification_preferences ADD COLUMN paused INTEGER NOT NULL DEFAULT 0")
        conn.execute("""CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'normal',
            source_url TEXT NOT NULL DEFAULT '',
            event_key TEXT NOT NULL,
            created_at TEXT NOT NULL,
            read_at TEXT,
            UNIQUE(user_id,event_key)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS notification_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notification_id INTEGER NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
            channel TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            attempt_count INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TEXT NOT NULL,
            delivered_at TEXT,
            last_error TEXT NOT NULL DEFAULT '',
            UNIQUE(notification_id,channel)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_user_created ON notifications(user_id,created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notification_delivery_due ON notification_deliveries(status,next_attempt_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS notification_push_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            endpoint TEXT NOT NULL UNIQUE,
            p256dh TEXT NOT NULL,
            auth TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS notification_contacts (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            phone_e164 TEXT NOT NULL DEFAULT '',
            phone_verified_at TEXT,
            consent_sms INTEGER NOT NULL DEFAULT 0,
            consent_whatsapp INTEGER NOT NULL DEFAULT 0,
            verification_hash TEXT NOT NULL DEFAULT '',
            verification_expires_at TEXT,
            verification_requested_at TEXT,
            verification_attempts INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )""")



def get_preferences(database_path, user_id):
    ensure_notifications_schema(database_path)
    with _connect_rows(database_path) as conn:
        row = conn.execute("SELECT * FROM notification_preferences WHERE user_id=?", (user_id,)).fetchone()
    if not row:
        return {"channels": dict(DEFAULT_CHANNELS), "exam_ids": [], "daily_digest": False,
                "weekly_digest": True, "monthly_digest": True, "quiet_start": "22:00",
                "quiet_end": "07:00", "deadline_reminders": [30,14,7,3,1], "paused": False}
    return {"channels": json.loads(row["channels_json"]), "exam_ids": json.loads(row["exam_ids_json"]),
            "daily_digest": bool(row["daily_digest"]), "weekly_digest": bool(row["weekly_digest"]),
            "monthly_digest": bool(row["monthly_digest"]), "quiet_start": row["quiet_start"],
            "quiet_end": row["quiet_end"], "deadline_reminders": json.loads(row["deadline_reminders_json"]), "paused": bool(row["paused"])}




PUSH_ALLOWED_HOSTS = {"fcm.googleapis.com","updates.push.services.mozilla.com","web.push.apple.com","wns.windows.com"}


def save_push_subscription(database_path,user_id,subscription):
    endpoint=subscription.get("endpoint","")
    keys=subscription.get("keys") or {}
    try:
        parsed=httpx.URL(endpoint) if isinstance(endpoint,str) else None
    except Exception:
        parsed=None
    if not parsed or parsed.scheme!="https" or parsed.host not in PUSH_ALLOWED_HOSTS or parsed.port not in {None,443}:
        raise ValueError("Unsupported browser push endpoint")
    p256dh,auth=keys.get("p256dh",""),keys.get("auth","")
    if not p256dh or not auth or len(endpoint)>2048:
        raise ValueError("Push subscription keys are incomplete")
    ensure_notifications_schema(database_path)
    stamp=now_iso()
    with _connect_rows(database_path) as conn:
        existing=conn.execute("SELECT user_id FROM notification_push_subscriptions WHERE endpoint=?",(endpoint,)).fetchone()
        if existing and int(existing["user_id"])!=int(user_id):
            raise ValueError("This browser push endpoint is already registered to another account")
        conn.execute("""INSERT INTO notification_push_subscriptions
            (user_id,endpoint,p256dh,auth,created_at,updated_at) VALUES(?,?,?,?,?,?)
            ON CONFLICT(endpoint) DO UPDATE SET p256dh=excluded.p256dh,
            auth=excluded.auth,updated_at=excluded.updated_at""",
            (user_id,endpoint,p256dh,auth,stamp,stamp))
    return {"status":"subscribed"}


def remove_push_subscription(database_path,user_id,endpoint):
    ensure_notifications_schema(database_path)
    with _connect_rows(database_path) as conn:
        cur=conn.execute("DELETE FROM notification_push_subscriptions WHERE user_id=? AND endpoint=?",
                         (user_id,endpoint))
    return cur.rowcount>0


def _send_push(database_path,user_id,title,body,source_url=""):
    private=os.getenv("VAPID_PRIVATE_KEY","")
    subject=os.getenv("VAPID_SUBJECT","mailto:admin@prepcompass.local")
    if not private:
        raise RuntimeError("VAPID_PRIVATE_KEY is not configured")
    try:
        from pywebpush import WebPushException, webpush
    except ImportError as exc:
        raise RuntimeError("pywebpush dependency is not installed") from exc
    with _connect_rows(database_path) as conn:
        subscriptions=conn.execute("SELECT id,endpoint,p256dh,auth FROM notification_push_subscriptions WHERE user_id=?",
                                   (user_id,)).fetchall()
    if not subscriptions:
        raise RuntimeError("No active browser push subscriptions")
    errors=[]
    for sub in subscriptions:
        try:
            webpush(subscription_info={"endpoint":sub["endpoint"],
                "keys":{"p256dh":sub["p256dh"],"auth":sub["auth"]}},
                data=json.dumps({"title":title,"body":body,"url":source_url or "/notifications"}),
                vapid_private_key=private,vapid_claims={"sub":subject},ttl=60)
        except Exception as exc:
            status=getattr(getattr(exc,"response",None),"status_code",None)
            if status in {404,410}:
                with _connect_rows(database_path) as conn:
                    conn.execute("DELETE FROM notification_push_subscriptions WHERE id=?",(sub["id"],))
            errors.append(f"{type(exc).__name__}: {str(exc)[:180]}")
    if errors:
        raise RuntimeError("; ".join(errors[:3]))


def get_notification_contact(database_path, user_id):
    ensure_notifications_schema(database_path)
    with _connect_rows(database_path) as conn:
        row=conn.execute("SELECT * FROM notification_contacts WHERE user_id=?",(user_id,)).fetchone()
    if not row:
        return {"phone_e164":"","phone_verified_at":None,"consent_sms":False,"consent_whatsapp":False}
    return {"phone_e164":row["phone_e164"],"phone_verified_at":row["phone_verified_at"],
            "consent_sms":bool(row["consent_sms"]),"consent_whatsapp":bool(row["consent_whatsapp"])}


def update_notification_contact_consent(database_path,user_id,consent_sms,consent_whatsapp):
    contact=get_notification_contact(database_path,user_id)
    if not contact["phone_verified_at"]:
        raise ValueError("Verify a phone number before changing messaging consent")
    with _connect_rows(database_path) as conn:
        row=conn.execute("SELECT channels_json FROM notification_preferences WHERE user_id=?",(user_id,)).fetchone()
        channels=json.loads(row["channels_json"]) if row else dict(DEFAULT_CHANNELS)
        if not consent_sms: channels["sms"]=False
        if not consent_whatsapp: channels["whatsapp"]=False
        conn.execute("""UPDATE notification_contacts SET consent_sms=?,consent_whatsapp=?,updated_at=?
            WHERE user_id=?""",(int(bool(consent_sms)),int(bool(consent_whatsapp)),now_iso(),user_id))
        if row:
            conn.execute("UPDATE notification_preferences SET channels_json=?,updated_at=? WHERE user_id=?",
                         (json.dumps(channels),now_iso(),user_id))
        if not consent_sms:
            conn.execute("""UPDATE notification_deliveries SET status='cancelled',
                last_error='SMS consent withdrawn by account holder' WHERE channel='sms'
                AND status IN ('queued','retry') AND notification_id IN
                (SELECT id FROM notifications WHERE user_id=?)""",(user_id,))
        if not consent_whatsapp:
            conn.execute("""UPDATE notification_deliveries SET status='cancelled',
                last_error='WhatsApp consent withdrawn by account holder' WHERE channel='whatsapp'
                AND status IN ('queued','retry') AND notification_id IN
                (SELECT id FROM notifications WHERE user_id=?)""",(user_id,))
    return get_notification_contact(database_path,user_id)


def request_phone_verification(database_path, user_id, phone_e164, consent_sms, consent_whatsapp=False):
    if not isinstance(phone_e164,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",phone_e164):
        raise ValueError("Enter a valid phone number in international E.164 format, e.g. +919876543210")
    if not consent_sms:
        raise ValueError("SMS consent is required to send a phone verification code")
    secret=os.getenv("NOTIFICATION_OTP_SECRET","")
    if len(secret)<32:
        raise RuntimeError("Set NOTIFICATION_OTP_SECRET to a random value of at least 32 characters")
    ensure_notifications_schema(database_path)
    with _connect_rows(database_path) as conn:
        row=conn.execute("SELECT verification_requested_at FROM notification_contacts WHERE user_id=?",(user_id,)).fetchone()
    if row and row["verification_requested_at"]:
        try:
            last=datetime.fromisoformat(row["verification_requested_at"])
            if (datetime.now(timezone.utc)-last).total_seconds()<60:
                raise ValueError("Wait at least 60 seconds before requesting another verification code")
        except ValueError as exc:
            if "Wait at least" in str(exc): raise
    code=f"{secrets.randbelow(1000000):06d}"
    digest=hmac.new(secret.encode(),f"{user_id}:{phone_e164}:{code}".encode(),hashlib.sha256).hexdigest()
    stamp=datetime.now(timezone.utc)
    with _connect_rows(database_path) as conn:
        conn.execute("""UPDATE notification_deliveries SET status='cancelled',
            last_error='Phone verification reset; pending delivery cancelled'
            WHERE channel IN ('sms','whatsapp') AND status IN ('queued','retry')
            AND notification_id IN (SELECT id FROM notifications WHERE user_id=?)""",(user_id,))
        conn.execute("""INSERT INTO notification_contacts
            (user_id,phone_e164,phone_verified_at,consent_sms,consent_whatsapp,
             verification_hash,verification_expires_at,verification_requested_at,
             verification_attempts,updated_at)
            VALUES(?,?,NULL,?,?,?, ?,?,0,?)
            ON CONFLICT(user_id) DO UPDATE SET phone_e164=excluded.phone_e164,
            phone_verified_at=NULL,consent_sms=excluded.consent_sms,
            consent_whatsapp=excluded.consent_whatsapp,verification_hash=excluded.verification_hash,
            verification_expires_at=excluded.verification_expires_at,
            verification_requested_at=excluded.verification_requested_at,
            verification_attempts=0,updated_at=excluded.updated_at""",
            (user_id,phone_e164,int(bool(consent_sms)),int(bool(consent_whatsapp)),digest,
             (stamp+timedelta(minutes=10)).isoformat(),stamp.isoformat(),stamp.isoformat()))
    _send_sms(phone_e164,f"Your PrepCompass verification code is {code}. It expires in 10 minutes. Do not share this code.")
    return {"status":"sent","expires_in_seconds":600,"resend_after_seconds":60}


def verify_phone_number(database_path, user_id, code):
    if not isinstance(code,str) or not re.fullmatch(r"\d{6}",code):
        raise ValueError("Enter the six-digit verification code")
    secret=os.getenv("NOTIFICATION_OTP_SECRET","")
    if len(secret)<32:
        raise RuntimeError("Phone verification is not configured")
    incorrect=False
    with _connect_rows(database_path) as conn:
        row=conn.execute("SELECT * FROM notification_contacts WHERE user_id=?",(user_id,)).fetchone()
        if not row or not row["verification_hash"]:
            raise ValueError("Request a verification code first")
        if row["verification_expires_at"] and row["verification_expires_at"]<=now_iso():
            raise ValueError("Verification code expired; request a new one")
        if int(row["verification_attempts"])>=5:
            raise ValueError("Too many incorrect codes; request a new one")
        digest=hmac.new(secret.encode(),f"{user_id}:{row['phone_e164']}:{code}".encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(digest,row["verification_hash"]):
            conn.execute("UPDATE notification_contacts SET verification_attempts=verification_attempts+1 WHERE user_id=?",(user_id,))
            incorrect=True
        else:
            conn.execute("""UPDATE notification_contacts SET phone_verified_at=?,verification_hash='',
                verification_expires_at=NULL,verification_attempts=0,updated_at=? WHERE user_id=?""",
                (now_iso(),now_iso(),user_id))
    if incorrect:
        raise ValueError("Incorrect verification code")
    return get_notification_contact(database_path,user_id)


def save_preferences(database_path, user_id, payload):
    ensure_notifications_schema(database_path)
    channels = dict(DEFAULT_CHANNELS)
    channels.update({key: bool(value) for key, value in (payload.get("channels") or {}).items() if key in CHANNELS})
    if channels["sms"] or channels["whatsapp"]:
        contact = get_notification_contact(database_path,user_id)
        if not contact["phone_verified_at"]:
            raise ValueError("Complete phone verification before enabling SMS or WhatsApp")
        if channels["sms"] and not contact["consent_sms"]:
            raise ValueError("Explicit SMS consent is required")
        if channels["whatsapp"] and not contact["consent_whatsapp"]:
            raise ValueError("Explicit WhatsApp consent is required")
    if channels["push"]:
        with _connect_rows(database_path) as conn:
            subscriptions=conn.execute("SELECT COUNT(*) AS count FROM notification_push_subscriptions WHERE user_id=?",(user_id,)).fetchone()
        if not subscriptions or int(subscriptions["count"])<1:
            raise ValueError("Subscribe this browser or device to push notifications before enabling push")
    exams = sorted(set(str(x) for x in payload.get("exam_ids", []) if str(x) in
                       {"upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"}))
    reminders = sorted(set(int(x) for x in payload.get("deadline_reminders", [30,14,7,3,1])
                           if int(x) in {30,14,7,3,1}), reverse=True)
    start = payload.get("quiet_start", "22:00")
    end = payload.get("quiet_end", "07:00")
    for value in (start, end):
        if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
            raise ValueError("Quiet hours must use HH:MM")
        hour, minute = value.split(":")
        if not hour.isdigit() or not minute.isdigit() or int(hour)>23 or int(minute)>59:
            raise ValueError("Quiet hours must use HH:MM")
    with _connect_rows(database_path) as conn:
        conn.execute("""INSERT INTO notification_preferences
            (user_id,channels_json,exam_ids_json,daily_digest,weekly_digest,monthly_digest,
             quiet_start,quiet_end,deadline_reminders_json,paused,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET channels_json=excluded.channels_json,
            exam_ids_json=excluded.exam_ids_json,daily_digest=excluded.daily_digest,
            weekly_digest=excluded.weekly_digest,monthly_digest=excluded.monthly_digest,
            quiet_start=excluded.quiet_start,quiet_end=excluded.quiet_end,
            deadline_reminders_json=excluded.deadline_reminders_json,paused=excluded.paused,updated_at=excluded.updated_at""",
            (user_id,json.dumps(channels),json.dumps(exams),int(bool(payload.get("daily_digest"))),
             int(bool(payload.get("weekly_digest", True))),int(bool(payload.get("monthly_digest", True))),
             start,end,json.dumps(reminders),int(bool(payload.get("paused", False))),now_iso()))
    return get_preferences(database_path, user_id)


def enqueue_notification(database_path, user_id, category, title, body, event_key,
                         priority="normal", source_url=""):
    """Persist an in-app event and channel deliveries once per user/event key."""
    ensure_notifications_schema(database_path)
    prefs = get_preferences(database_path, user_id)
    stamp = now_iso()
    with _connect_rows(database_path) as conn:
        conn.execute("""INSERT INTO notifications
            (user_id,category,title,body,priority,source_url,event_key,created_at)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(user_id,event_key) DO NOTHING""",
            (user_id,category,title,body,priority,source_url,event_key,stamp))
        row = conn.execute("SELECT id FROM notifications WHERE user_id=? AND event_key=?",
                           (user_id,event_key)).fetchone()
        notification_id = int(row["id"])
        for channel, enabled in prefs["channels"].items():
            if enabled and not prefs["paused"]:
                conn.execute("""INSERT INTO notification_deliveries
                    (notification_id,channel,status,attempt_count,next_attempt_at)
                    VALUES(?,?,'queued',0,?) ON CONFLICT(notification_id,channel) DO NOTHING""",
                    (notification_id,channel,stamp))
    return notification_id


def list_notifications(database_path, user_id, limit=50, unread_only=False):
    ensure_notifications_schema(database_path)
    query = """SELECT n.*, (SELECT COUNT(*) FROM notification_deliveries d
              WHERE d.notification_id=n.id) AS delivery_count
              FROM notifications n WHERE n.user_id=?"""
    args = [user_id]
    if unread_only:
        query += " AND n.read_at IS NULL"
    query += " ORDER BY n.created_at DESC LIMIT ?"
    args.append(max(1,min(100,int(limit))))
    with _connect_rows(database_path) as conn:
        rows = conn.execute(query,args).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            deliveries = conn.execute("""SELECT channel,status,attempt_count,delivered_at,last_error
                FROM notification_deliveries WHERE notification_id=? ORDER BY channel""",
                (item["id"],)).fetchall()
            item["deliveries"] = [dict(delivery) for delivery in deliveries]
            items.append(item)
    return items


def mark_read(database_path, user_id, notification_id):
    with _connect_rows(database_path) as conn:
        cur = conn.execute("UPDATE notifications SET read_at=? WHERE id=? AND user_id=?",
                           (now_iso(),notification_id,user_id))
        return cur.rowcount > 0


def run_exam_deadline_notifications(database_path=DATABASE):
    """Queue reminders only for approved, target-exam dates and user-selected intervals."""
    from app.exam_intelligence import list_user_deadline_alerts
    ensure_notifications_schema(database_path)
    with _connect_rows(database_path) as conn:
        users = [int(row["id"]) for row in conn.execute("SELECT id FROM users").fetchall()]
    queued = 0
    for user_id in users:
        prefs = get_preferences(database_path, user_id)
        allowed_exams = set(prefs["exam_ids"])
        reminders = set(prefs["deadline_reminders"])
        for alert in list_user_deadline_alerts(database_path, user_id):
            days = int(alert["days_remaining"])
            if days not in reminders or (allowed_exams and alert["exam_id"] not in allowed_exams):
                continue
            event_key = f"exam-deadline:{alert['notice_id']}:{alert['event_type']}:{days}"
            title = f"{alert['title']} — {alert['event_type'].replace('_',' ')}"
            body = f"Deadline/event date: {alert['event_date']} ({days} days remaining). This is based on an approved official notice. Verify the details on the source portal."
            enqueue_notification(database_path,user_id,"government_exam",title,body,event_key,
                                 "urgent" if days <= 3 else "normal",alert["notice_url"])
            queued += 1
    return {"users_checked":len(users),"reminders_queued":queued}



def _weekly_learning_signals(database_path,user_id,week_start,week_end):
    signals={"mock_attempts":0,"topic_accuracy":[],"weak_mastery_topics":[],
             "revisions_due":0,"mains_evaluations":0}
    try:
        from app.assessment_intelligence import performance_analytics
        analytics=performance_analytics(database_path,user_id)
        signals["mock_attempts"]=int(analytics.get("submitted_attempts",0))
        signals["topic_accuracy"]=[{"topic":item.get("topic_label"),"accuracy_percent":item.get("accuracy_percent"),
                                    "attempts":item.get("attempts")} for item in analytics.get("topics",[])[:8]]
    except Exception:
        pass
    with _connect_rows(database_path) as conn:
        try:
            rows=conn.execute("""SELECT topic_label,accuracy_percent,mastery_level
                FROM learning_topic_mastery WHERE user_id=? ORDER BY mastery_score ASC LIMIT 5""",
                (user_id,)).fetchall()
            signals["weak_mastery_topics"]=[{"topic":row["topic_label"],"accuracy_percent":row["accuracy_percent"],
                                              "mastery_level":row["mastery_level"]} for row in rows]
        except Exception:
            pass
        try:
            row=conn.execute("""SELECT COUNT(*) AS due FROM learning_revision_schedule
                WHERE user_id=? AND due_date<=?""",(user_id,week_end)).fetchone()
            signals["revisions_due"]=int(row["due"] or 0)
        except Exception:
            pass
        try:
            row=conn.execute("""SELECT COUNT(*) AS total FROM mains_answer_evaluations
                WHERE user_id=? AND status='evaluated' AND created_at>=? AND created_at<=?""",
                (user_id,week_start+"T00:00:00",week_end+"T23:59:59")).fetchone()
            signals["mains_evaluations"]=int(row["total"] or 0)
        except Exception:
            pass
    return signals


def _generate_weekly_coach_summary(input_data):
    """Use only configured free/local AI providers; return no result if unavailable."""
    try:
        from app.ai_provider import generate_json
        result=asyncio.run(generate_json(
            instructions=("You are a careful civil-services study coach. Use only the supplied student metrics. "
                "Do not invent performance data. Return JSON with summary (one short paragraph), "
                "strengths (up to 3 strings), weak_topics (up to 3 strings), and next_week_actions (up to 4 strings). "
                "If evidence is insufficient, explicitly say so. Be practical and encouraging."),
            input_data=input_data,max_output_tokens=900))
        return {
            "summary":str(result.get("summary",""))[:700],
            "strengths":[str(x)[:180] for x in result.get("strengths",[])[:3]],
            "weak_topics":[str(x)[:180] for x in result.get("weak_topics",[])[:3]],
            "next_week_actions":[str(x)[:180] for x in result.get("next_week_actions",[])[:4]],
        }
    except Exception:
        return None


def run_weekly_progress_notifications(database_path=DATABASE, now=None):
    """Create a progress snapshot with optional free/local AI coaching after week end."""
    local_now = now or datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
    if local_now.weekday() != 6 or local_now.hour < 20:
        return {"status":"not_due","reports_queued":0}
    week_start = (local_now.date()-timedelta(days=6)).isoformat()
    week_end = local_now.date().isoformat()
    with _connect_rows(database_path) as conn:
        profiles = conn.execute("""SELECT p.user_id,p.daily_hours,p.selected_days,u.display_name
            FROM planner_profiles p JOIN users u ON u.id=p.user_id""").fetchall()
    queued = 0
    for profile in profiles:
        user_id = int(profile["user_id"])
        if not get_preferences(database_path, user_id)["weekly_digest"]:
            continue
        with _connect_rows(database_path) as conn:
            totals = conn.execute("""SELECT COALESCE(SUM(duration_minutes),0) AS minutes,
                COUNT(*) AS sessions FROM study_sessions
                WHERE user_id=? AND studied_on BETWEEN ? AND ?""",
                (user_id,week_start,week_end)).fetchone()
            subjects = conn.execute("""SELECT subject,SUM(duration_minutes) AS minutes
                FROM study_sessions WHERE user_id=? AND studied_on BETWEEN ? AND ?
                GROUP BY subject ORDER BY minutes DESC LIMIT 3""",
                (user_id,week_start,week_end)).fetchall()
        try:
            selected_days = json.loads(profile["selected_days"] or "[]")
        except (TypeError,ValueError):
            selected_days = []
        planned = int(round(float(profile["daily_hours"] or 0)*60*len(selected_days)))
        actual = int(totals["minutes"] or 0)
        subject_summary = ", ".join(f"{row['subject']}: {int(row['minutes'])} min" for row in subjects) or "No logged study sessions"
        percentage = round(actual/planned*100) if planned else 0
        title = "Your weekly preparation report"

        signals=_weekly_learning_signals(database_path,user_id,week_start,week_end)
        coach=_generate_weekly_coach_summary({
            "planned_minutes":planned,"actual_minutes":actual,"completion_percent":percentage,
            "study_sessions":int(totals["sessions"] or 0),"top_subjects":subject_summary,
            "mock_attempts":signals["mock_attempts"],"topic_accuracy":signals["topic_accuracy"],
            "weak_mastery_topics":signals["weak_mastery_topics"],
            "revision_items_due":signals["revisions_due"],"mains_answer_evaluations":signals["mains_evaluations"],
        })
        body = (f"Week {week_start} to {week_end}: {actual} of {planned} planned minutes "
                f"({percentage}%). Logged {int(totals['sessions'] or 0)} study sessions. "
                f"Top subjects: {subject_summary}.")
        if coach:
            body += " AI study coach: " + (coach["summary"] or "Review your performance dashboard.")
            if coach["weak_topics"]:
                body += " Topics to revisit: " + "; ".join(coach["weak_topics"])
            if coach["next_week_actions"]:
                body += " Next-week priorities: " + "; ".join(coach["next_week_actions"])
        else:
            body += " AI coach insights were unavailable this week; review your diagnostics and assessment dashboard."
        enqueue_notification(database_path,user_id,"preparation_progress",title,body,
                             f"weekly-progress:{week_start}", "normal")
        queued += 1
    return {"status":"completed","reports_queued":queued}



def run_daily_and_monthly_progress_notifications(database_path=DATABASE, now=None):
    """Queue opted-in daily and month-end progress summaries in India local time."""
    local_now = now or datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
    if local_now.hour < 20:
        return {"status":"not_due","daily_queued":0,"monthly_queued":0}
    today = local_now.date()
    month_start = today.replace(day=1)
    last_day = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    with _connect_rows(database_path) as conn:
        profiles = conn.execute("""SELECT p.user_id,p.daily_hours,p.selected_days
            FROM planner_profiles p JOIN users u ON u.id=p.user_id""").fetchall()
    daily_queued = monthly_queued = 0
    for profile in profiles:
        user_id = int(profile["user_id"])
        prefs = get_preferences(database_path,user_id)
        if not prefs["daily_digest"] and not (prefs["monthly_digest"] and today == last_day):
            continue
        try:
            selected_days = set(int(x) for x in json.loads(profile["selected_days"] or "[]"))
        except (TypeError,ValueError):
            selected_days = set()
        daily_start = today.isoformat()
        with _connect_rows(database_path) as conn:
            today_row = conn.execute("""SELECT COALESCE(SUM(duration_minutes),0) AS minutes,
                COUNT(*) AS sessions FROM study_sessions WHERE user_id=? AND studied_on=?""",
                (user_id,daily_start)).fetchone()
            today_subjects = conn.execute("""SELECT subject,SUM(duration_minutes) AS minutes
                FROM study_sessions WHERE user_id=? AND studied_on=? GROUP BY subject
                ORDER BY minutes DESC LIMIT 3""",(user_id,daily_start)).fetchall()
        actual_today = int(today_row["minutes"] or 0)
        planned_today = int(round(float(profile["daily_hours"] or 0)*60)) if today.weekday() in selected_days else 0
        if prefs["daily_digest"]:
            top = ", ".join(f"{row['subject']}: {int(row['minutes'])} min" for row in today_subjects) or "No logged study sessions"
            percent = round(actual_today/planned_today*100) if planned_today else 0
            enqueue_notification(database_path,user_id,"preparation_progress","Your daily preparation summary",
                f"{daily_start}: {actual_today} of {planned_today} planned minutes ({percent}%). "
                f"Sessions: {int(today_row['sessions'] or 0)}. Subjects: {top}.",
                f"daily-progress:{daily_start}","normal")
            daily_queued += 1
        if prefs["monthly_digest"] and today == last_day:
            with _connect_rows(database_path) as conn:
                month_row = conn.execute("""SELECT COALESCE(SUM(duration_minutes),0) AS minutes,
                    COUNT(*) AS sessions FROM study_sessions WHERE user_id=? AND studied_on BETWEEN ? AND ?""",
                    (user_id,month_start.isoformat(),today.isoformat())).fetchone()
                month_subjects = conn.execute("""SELECT subject,SUM(duration_minutes) AS minutes
                    FROM study_sessions WHERE user_id=? AND studied_on BETWEEN ? AND ?
                    GROUP BY subject ORDER BY minutes DESC LIMIT 5""",
                    (user_id,month_start.isoformat(),today.isoformat())).fetchall()
            planned_days = sum(1 for offset in range((today-month_start).days+1)
                               if (month_start+timedelta(days=offset)).weekday() in selected_days)
            planned_month = int(round(float(profile["daily_hours"] or 0)*60*planned_days))
            actual_month = int(month_row["minutes"] or 0)
            month_percent = round(actual_month/planned_month*100) if planned_month else 0
            month_top = ", ".join(f"{row['subject']}: {int(row['minutes'])} min" for row in month_subjects) or "No logged study sessions"
            enqueue_notification(database_path,user_id,"preparation_progress","Your monthly preparation report",
                f"{month_start.isoformat()} to {today.isoformat()}: {actual_month} of {planned_month} planned minutes "
                f"({month_percent}%). Sessions: {int(month_row['sessions'] or 0)}. "
                f"Most-studied subjects: {month_top}. Review weak topics and set next month's targets.",
                f"monthly-progress:{today.strftime('%Y-%m')}","normal")
            monthly_queued += 1
    return {"status":"completed","daily_queued":daily_queued,"monthly_queued":monthly_queued}


def _send_email(recipient, title, body):
    host = os.getenv("SMTP_HOST", "")
    if not host: raise RuntimeError("SMTP_HOST is not configured")
    message = EmailMessage()
    message["Subject"] = title
    message["From"] = os.getenv("SMTP_FROM", os.getenv("SMTP_USER", ""))
    message["To"] = recipient
    message.set_content(body)
    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=20) as server:
        if os.getenv("SMTP_STARTTLS", "true").lower() in {"1","true","yes"}: server.starttls()
        if os.getenv("SMTP_USER"): server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
        server.send_message(message)


def _send_sms(recipient, body):
    sid, token = os.getenv("TWILIO_ACCOUNT_SID",""), os.getenv("TWILIO_AUTH_TOKEN","")
    sender = os.getenv("TWILIO_FROM","")
    if not (sid and token and sender): raise RuntimeError("Twilio SMS credentials are not configured")
    response = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data={"To":recipient,"From":sender,"Body":body},auth=(sid,token),timeout=20)
    response.raise_for_status()


def _send_whatsapp(recipient, title, body):
    token, phone_id = os.getenv("WHATSAPP_ACCESS_TOKEN",""), os.getenv("WHATSAPP_PHONE_NUMBER_ID","")
    if not (token and phone_id): raise RuntimeError("WhatsApp Cloud API credentials are not configured")
    template = os.getenv("WHATSAPP_TEMPLATE_NAME","")
    if not template: raise RuntimeError("Approved WhatsApp template is not configured")
    response = httpx.post(f"https://graph.facebook.com/v21.0/{phone_id}/messages",
        headers={"Authorization":f"Bearer {token}"},
        json={"messaging_product":"whatsapp","to":recipient,"type":"template",
              "template":{"name":template,"language":{"code":os.getenv("WHATSAPP_TEMPLATE_LANGUAGE","en")},
                           "components":[{"type":"body","parameters":[{"type":"text","text":title[:120]},
                            {"type":"text","text":body[:900]}]}]}},timeout=20)
    response.raise_for_status()


def _quiet_until(preferences, now=None):
    """Return UTC retry time while inside configured Asia/Kolkata quiet hours."""
    from zoneinfo import ZoneInfo
    local_tz = ZoneInfo(os.getenv("PREPCOMPASS_TIMEZONE", "Asia/Kolkata"))
    current = (now or datetime.now(timezone.utc)).astimezone(local_tz)
    start_h, start_m = map(int, preferences["quiet_start"].split(":"))
    end_h, end_m = map(int, preferences["quiet_end"].split(":"))
    start = current.replace(hour=start_h,minute=start_m,second=0,microsecond=0)
    end = current.replace(hour=end_h,minute=end_m,second=0,microsecond=0)
    if start == end:
        return None
    if start < end:
        quiet = start <= current < end
    else:
        quiet = current >= start or current < end
    if not quiet:
        return None
    if current < end:
        next_end = end
    else:
        next_end = end + timedelta(days=1)
    return next_end.astimezone(timezone.utc).isoformat()


def process_delivery_queue(database_path=DATABASE, limit=50, sender_overrides=None):
    """Send due deliveries; transient failures back off and are retained for inspection."""
    ensure_notifications_schema(database_path)
    senders = {"email":_send_email,"sms":_send_sms,"whatsapp":_send_whatsapp}
    senders.update(sender_overrides or {})
    with _connect_rows(database_path) as conn:
        due = conn.execute("""SELECT d.id,d.notification_id,d.channel,d.attempt_count,
            n.user_id,n.title,n.body,n.priority,n.source_url,u.email,c.phone_e164,c.phone_verified_at,c.consent_sms,c.consent_whatsapp
            FROM notification_deliveries d JOIN notifications n ON n.id=d.notification_id
            JOIN users u ON u.id=n.user_id LEFT JOIN notification_contacts c ON c.user_id=n.user_id
            WHERE d.status IN ('queued','retry') AND d.next_attempt_at<=?
            ORDER BY d.id LIMIT ?""",(now_iso(),max(1,min(200,limit)))).fetchall()
    sent = failed = skipped = 0
    for item in due:
        channel = item["channel"]
        preferences = get_preferences(database_path, int(item["user_id"]))
        if preferences["paused"] or not preferences["channels"].get(channel, False):
            with _connect_rows(database_path) as conn:
                conn.execute("UPDATE notification_deliveries SET status='cancelled',last_error='Notifications paused or channel disabled in user preferences' WHERE id=?",
                             (item["id"],))
            skipped += 1
            continue
        if item["priority"] != "urgent":
            quiet_until = _quiet_until(preferences)
            if quiet_until:
                with _connect_rows(database_path) as conn:
                    conn.execute("UPDATE notification_deliveries SET next_attempt_at=? WHERE id=?",
                                 (quiet_until,item["id"]))
                skipped += 1
                continue
        if channel == "push":
            try:
                _send_push(database_path,int(item["user_id"]),item["title"],item["body"],item["source_url"])
                with _connect_rows(database_path) as conn:
                    conn.execute("UPDATE notification_deliveries SET status='delivered',attempt_count=attempt_count+1,delivered_at=?,last_error='' WHERE id=?",
                                 (now_iso(),item["id"]))
                sent += 1
            except Exception as exc:
                attempts=int(item["attempt_count"])+1
                status="failed" if attempts>=8 else "retry"
                retry_at=(datetime.now(timezone.utc)+timedelta(minutes=min(1440,2**attempts))).isoformat()
                with _connect_rows(database_path) as conn:
                    conn.execute("UPDATE notification_deliveries SET status=?,attempt_count=?,next_attempt_at=?,last_error=? WHERE id=?",
                                 (status,attempts,retry_at,(type(exc).__name__+": "+str(exc))[:500],item["id"]))
                failed += 1
            continue
        if channel not in senders:
            skipped += 1
            continue
        try:
            recipient = item["email"] if channel == "email" else ""
            if channel in {"sms","whatsapp"}:
                recipient=item["phone_e164"] or ""
                consent_key="consent_sms" if channel=="sms" else "consent_whatsapp"
                if not recipient or not item["phone_verified_at"] or not item[consent_key]:
                    raise RuntimeError("Verified phone number and channel consent are required")
                if channel=="sms":
                    senders[channel](recipient,item["body"])
                else:
                    senders[channel](recipient,item["title"],item["body"])
            else:
                senders[channel](recipient,item["title"],item["body"])
            with _connect_rows(database_path) as conn:
                conn.execute("UPDATE notification_deliveries SET status='delivered',attempt_count=attempt_count+1,delivered_at=?,last_error='' WHERE id=?",
                             (now_iso(),item["id"]))
            sent += 1
        except Exception as exc:
            attempts = int(item["attempt_count"])+1
            status = "failed" if attempts >= 8 else "retry"
            retry_at = (datetime.now(timezone.utc)+timedelta(minutes=min(1440,2**attempts))).isoformat()
            with _connect_rows(database_path) as conn:
                conn.execute("UPDATE notification_deliveries SET status=?,attempt_count=?,next_attempt_at=?,last_error=? WHERE id=?",
                             (status,attempts,retry_at,(type(exc).__name__+": "+str(exc))[:500],item["id"]))
            failed += 1
    return {"status":"completed","due":len(due),"sent":sent,"failed":failed,"skipped":skipped}
