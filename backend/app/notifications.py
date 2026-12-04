"""User notification preferences, in-app inbox and reliable channel delivery.

External delivery is opt-in and disabled unless a provider is configured. In-app
notifications are persisted independently of email/SMS/WhatsApp provider status.
"""
from __future__ import annotations

import json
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


def save_preferences(database_path, user_id, payload):
    ensure_notifications_schema(database_path)
    channels = dict(DEFAULT_CHANNELS)
    channels.update({key: bool(value) for key, value in (payload.get("channels") or {}).items() if key in CHANNELS})
    if channels["sms"] or channels["whatsapp"] or channels["push"]:
        raise ValueError("SMS, WhatsApp and push delivery are not enabled until phone verification or push subscription setup is complete")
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


def run_weekly_progress_notifications(database_path=DATABASE, now=None):
    """Create a deterministic weekly progress snapshot after the week has ended."""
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
        body = (f"Week {week_start} to {week_end}: {actual} of {planned} planned minutes "
                f"({percentage}%). Logged {int(totals['sessions'] or 0)} study sessions. "
                f"Top subjects: {subject_summary}. Use your dashboard to review weak areas and plan next week.")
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
            n.user_id,n.title,n.body,n.priority,u.email
            FROM notification_deliveries d JOIN notifications n ON n.id=d.notification_id
            JOIN users u ON u.id=n.user_id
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
        if channel != "push" and item["priority"] != "urgent":
            quiet_until = _quiet_until(preferences)
            if quiet_until:
                with _connect_rows(database_path) as conn:
                    conn.execute("UPDATE notification_deliveries SET next_attempt_at=? WHERE id=?",
                                 (quiet_until,item["id"]))
                skipped += 1
                continue
        if channel == "push":
            error = "Browser/native push provider is not configured"
            with _connect_rows(database_path) as conn:
                conn.execute("UPDATE notification_deliveries SET status='disabled',last_error=? WHERE id=?",
                             (error,item["id"]))
            skipped += 1
            continue
        if channel not in senders:
            skipped += 1
            continue
        try:
            recipient = item["email"] if channel == "email" else ""
            if channel in {"sms","whatsapp"}:
                # Contact details are deliberately not inferred from email or user profile.
                raise RuntimeError("Add and verify a phone number before enabling this channel")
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
