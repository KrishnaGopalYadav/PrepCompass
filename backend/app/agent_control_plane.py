"""Durable, idempotent task ledger for PrepCompass agent workflows.

PostgreSQL is the production queue authority. SQLite support keeps local tests and
single-process development deterministic. Redis is deliberately not used as the
source of truth for task state.
"""
from __future__ import annotations

import json
import inspect
import random
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app import db

TASK_STATES = {"queued", "leased", "running", "retry_wait", "succeeded", "failed", "dead_letter", "cancelled"}
TERMINAL_STATES = {"succeeded", "failed", "dead_letter", "cancelled"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime | None = None) -> str:
    value = value or utc_now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _row_dict(row) -> dict | None:
    return dict(row) if row is not None else None


def ensure_agent_control_plane_schema(database_path) -> None:
    """Create queue/control-plane tables and indexes idempotently."""
    with db.connect(database_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_registry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT NOT NULL UNIQUE,
            version TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            config_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL UNIQUE,
            scope TEXT NOT NULL DEFAULT 'global',
            tenant_id TEXT,
            region_id TEXT,
            cell_id TEXT,
            agent_id TEXT NOT NULL,
            agent_version TEXT NOT NULL,
            task_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            payload_schema_version INTEGER NOT NULL DEFAULT 1,
            idempotency_key TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 0,
            queue_class TEXT NOT NULL DEFAULT 'default',
            state TEXT NOT NULL DEFAULT 'queued',
            scheduled_at TEXT NOT NULL,
            deadline_at TEXT,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            lease_owner TEXT,
            lease_token TEXT,
            lease_until TEXT,
            heartbeat_at TEXT,
            result_json TEXT,
            error_class TEXT,
            error_message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT,
            UNIQUE(scope, agent_id, task_type, idempotency_key)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_task_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            attempt_number INTEGER NOT NULL,
            lease_owner TEXT NOT NULL,
            lease_token TEXT NOT NULL,
            state TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            error_class TEXT,
            error_message TEXT NOT NULL DEFAULT '',
            result_json TEXT,
            UNIQUE(task_id, attempt_number)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_outbox_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL UNIQUE,
            aggregate_id TEXT NOT NULL,
            aggregate_version INTEGER NOT NULL DEFAULT 1,
            event_type TEXT NOT NULL,
            schema_version INTEGER NOT NULL DEFAULT 1,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            published_at TEXT,
            publish_attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT ''
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_inbox_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            consumer_name TEXT NOT NULL,
            event_id TEXT NOT NULL,
            received_at TEXT NOT NULL,
            UNIQUE(consumer_name, event_id)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_id TEXT NOT NULL UNIQUE,
            agent_id TEXT NOT NULL,
            agent_version TEXT NOT NULL,
            task_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            interval_seconds INTEGER NOT NULL,
            queue_class TEXT NOT NULL DEFAULT 'default',
            priority INTEGER NOT NULL DEFAULT 0,
            enabled INTEGER NOT NULL DEFAULT 1,
            next_run_at TEXT NOT NULL,
            last_enqueued_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_tasks_ready ON agent_tasks(state, queue_class, scheduled_at, priority)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_tasks_lease ON agent_tasks(state, lease_until)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_tasks_tenant ON agent_tasks(tenant_id, state, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_outbox_pending ON agent_outbox_events(published_at, created_at)")


def register_agent(database_path, agent_id: str, version: str, description: str = "",
                   config: dict | None = None, enabled: bool = True) -> dict:
    if not agent_id.strip() or not version.strip():
        raise ValueError("agent_id and version are required")
    ensure_agent_control_plane_schema(database_path)
    stamp = _stamp()
    with db.connect(database_path) as conn:
        conn.execute("""INSERT INTO agent_registry(agent_id,version,description,enabled,config_json,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(agent_id) DO UPDATE SET version=excluded.version,
            description=excluded.description,enabled=excluded.enabled,
            config_json=excluded.config_json,updated_at=excluded.updated_at""",
            (agent_id, version, description, int(enabled), _json(config or {}), stamp, stamp))
    return {"agent_id": agent_id, "version": version, "enabled": bool(enabled)}


def enqueue_task(database_path, *, agent_id: str, agent_version: str, task_type: str,
                 idempotency_key: str, payload: dict | None = None, scope: str = "global",
                 tenant_id: str | None = None, region_id: str | None = None,
                 cell_id: str | None = None, payload_schema_version: int = 1,
                 priority: int = 0, queue_class: str = "default",
                 scheduled_at: datetime | None = None, deadline_at: datetime | None = None,
                 max_attempts: int = 5) -> dict:
    """Enqueue once per logical idempotency key; repeated calls return same task."""
    if not all(isinstance(v, str) and v.strip() for v in (agent_id, agent_version, task_type, idempotency_key, scope, queue_class)):
        raise ValueError("agent, version, task type, idempotency key, scope and queue class are required")
    if not isinstance(payload_schema_version, int) or payload_schema_version < 1:
        raise ValueError("payload_schema_version must be a positive integer")
    if not isinstance(max_attempts, int) or not 1 <= max_attempts <= 100:
        raise ValueError("max_attempts must be between 1 and 100")
    ensure_agent_control_plane_schema(database_path)
    stamp = _stamp()
    task_id = str(uuid.uuid4())
    with db.connect(database_path) as conn:
        agent = conn.execute("SELECT version,enabled FROM agent_registry WHERE agent_id=?", (agent_id,)).fetchone()
        if not agent or not bool(agent["enabled"]):
            raise ValueError(f"Agent is not registered or is disabled: {agent_id}")
        if str(agent["version"]) != agent_version:
            raise ValueError("Requested agent version does not match the registered version")
        conn.execute("""INSERT INTO agent_tasks(
            task_id,scope,tenant_id,region_id,cell_id,agent_id,agent_version,task_type,
            payload_json,payload_schema_version,idempotency_key,priority,queue_class,state,
            scheduled_at,deadline_at,attempts,max_attempts,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'queued',?,?,?,?,?,?)
            ON CONFLICT(scope,agent_id,task_type,idempotency_key) DO NOTHING""",
            (task_id,scope,tenant_id,region_id,cell_id,agent_id,agent_version,task_type,
             _json(payload or {}),payload_schema_version,idempotency_key,int(priority),queue_class,
             _stamp(scheduled_at),_stamp(deadline_at) if deadline_at else None,0,max_attempts,stamp,stamp))
        row = conn.execute("""SELECT task_id,state,created_at FROM agent_tasks
            WHERE scope=? AND agent_id=? AND task_type=? AND idempotency_key=?""",
            (scope,agent_id,task_type,idempotency_key)).fetchone()
    return {"task_id": row["task_id"], "state": row["state"], "created_at": row["created_at"],
            "deduplicated": row["task_id"] != task_id}


def claim_tasks(database_path, worker_id: str, *, queue_class: str = "default",
                limit: int = 1, lease_seconds: int = 90,
                now: datetime | None = None) -> list[dict]:
    """Atomically claim ready tasks; PostgreSQL workers use SKIP LOCKED."""
    if not worker_id.strip():
        raise ValueError("worker_id is required")
    limit = max(1, min(100, int(limit)))
    lease_seconds = max(10, min(3600, int(lease_seconds)))
    ensure_agent_control_plane_schema(database_path)
    current = now or utc_now()
    stamp = _stamp(current)
    until = _stamp(current + timedelta(seconds=lease_seconds))
    claimed = []
    with db.connect(database_path) as conn:
        if getattr(conn, "is_postgres", False):
            rows = conn.execute("""WITH candidates AS (
                SELECT task_id FROM agent_tasks
                WHERE state IN ('queued','retry_wait') AND scheduled_at<=?
                  AND (deadline_at IS NULL OR deadline_at>?) AND queue_class=?
                ORDER BY priority DESC,scheduled_at ASC,created_at ASC
                LIMIT ? FOR UPDATE SKIP LOCKED
            )
            UPDATE agent_tasks AS t SET state='leased',lease_owner=?,lease_token=?,
                lease_until=?,heartbeat_at=?,attempts=t.attempts+1,updated_at=?
            FROM candidates WHERE t.task_id=candidates.task_id
            RETURNING t.*""",
            (stamp,stamp,queue_class,limit,worker_id,str(uuid.uuid4()),until,stamp,stamp)).fetchall()
            # A unique lease token is assigned below per task before attempts are recorded.
            for row in rows:
                item = dict(row)
                token = str(uuid.uuid4())
                conn.execute("UPDATE agent_tasks SET lease_token=? WHERE task_id=?", (token,item["task_id"]))
                item["lease_token"] = token
                claimed.append(item)
        else:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("""SELECT * FROM agent_tasks
                WHERE state IN ('queued','retry_wait') AND scheduled_at<=?
                  AND (deadline_at IS NULL OR deadline_at>?) AND queue_class=?
                ORDER BY priority DESC,scheduled_at ASC,created_at ASC LIMIT ?""",
                (stamp,stamp,queue_class,limit)).fetchall()
            for row in rows:
                item = dict(row)
                token = str(uuid.uuid4())
                attempt = int(item["attempts"]) + 1
                conn.execute("""UPDATE agent_tasks SET state='leased',lease_owner=?,lease_token=?,
                    lease_until=?,heartbeat_at=?,attempts=?,updated_at=? WHERE task_id=? AND state IN ('queued','retry_wait')""",
                    (worker_id,token,until,stamp,attempt,stamp,item["task_id"]))
                item.update({"state":"leased","lease_owner":worker_id,"lease_token":token,
                             "lease_until":until,"heartbeat_at":stamp,"attempts":attempt})
                claimed.append(item)
        for item in claimed:
            conn.execute("""INSERT INTO agent_task_attempts
                (task_id,attempt_number,lease_owner,lease_token,state,started_at)
                VALUES(?,?,?,?,'leased',?)""",
                (item["task_id"],item["attempts"],worker_id,item["lease_token"],stamp))
    for item in claimed:
        item["payload"] = json.loads(item.pop("payload_json") or "{}")
    return claimed


def _owned_task(conn, task_id: str, worker_id: str, lease_token: str, now: datetime):
    return conn.execute("""SELECT task_id,attempts,state FROM agent_tasks
        WHERE task_id=? AND lease_owner=? AND lease_token=? AND state IN ('leased','running')
          AND lease_until>?""", (task_id,worker_id,lease_token,_stamp(now))).fetchone()


def heartbeat_task(database_path, task_id: str, worker_id: str, lease_token: str,
                   *, lease_seconds: int = 90, now: datetime | None = None) -> bool:
    current = now or utc_now()
    stamp, until = _stamp(current), _stamp(current + timedelta(seconds=max(10,min(3600,lease_seconds))))
    with db.connect(database_path) as conn:
        owned = _owned_task(conn,task_id,worker_id,lease_token,current)
        if not owned:
            return False
        conn.execute("""UPDATE agent_tasks SET state='running',heartbeat_at=?,lease_until=?,updated_at=?
            WHERE task_id=? AND lease_owner=? AND lease_token=?""",
            (stamp,until,stamp,task_id,worker_id,lease_token))
        conn.execute("""UPDATE agent_task_attempts SET state='running'
            WHERE task_id=? AND attempt_number=? AND lease_token=?""",
            (task_id,owned["attempts"],lease_token))
    return True


def complete_task(database_path, task_id: str, worker_id: str, lease_token: str,
                  result: dict | None = None, *, now: datetime | None = None) -> bool:
    current = now or utc_now()
    stamp = _stamp(current)
    event_id = str(uuid.uuid4())
    with db.connect(database_path) as conn:
        owned = _owned_task(conn,task_id,worker_id,lease_token,current)
        if not owned:
            return False
        conn.execute("""UPDATE agent_tasks SET state='succeeded',result_json=?,lease_owner=NULL,
            lease_token=NULL,lease_until=NULL,completed_at=?,updated_at=?,error_class=NULL,error_message=''
            WHERE task_id=? AND lease_owner=? AND lease_token=?""",
            (_json(result or {}),stamp,stamp,task_id,worker_id,lease_token))
        conn.execute("""UPDATE agent_task_attempts SET state='succeeded',finished_at=?,result_json=?
            WHERE task_id=? AND attempt_number=? AND lease_token=?""",
            (stamp,_json(result or {}),task_id,owned["attempts"],lease_token))
        conn.execute("""INSERT INTO agent_outbox_events
            (event_id,aggregate_id,event_type,schema_version,payload_json,created_at)
            VALUES(?,?,'agent.task.succeeded',1,?,?)""",
            (event_id,task_id,_json({"task_id":task_id,"result":result or {}}),stamp))
    return True


def fail_task(database_path, task_id: str, worker_id: str, lease_token: str,
              error: Exception | str, *, retryable: bool = True, now: datetime | None = None,
              jitter: float = 0.1) -> dict | None:
    current = now or utc_now()
    stamp = _stamp(current)
    with db.connect(database_path) as conn:
        owned = _owned_task(conn,task_id,worker_id,lease_token,current)
        if not owned:
            return None
        attempts = int(owned["attempts"])
        row = conn.execute("SELECT max_attempts FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()
        exhausted = attempts >= int(row["max_attempts"])
        state = "retry_wait" if retryable and not exhausted else "dead_letter"
        delay = min(86400, 2 ** min(attempts, 16))
        delay = max(1, int(delay * (1 + random.uniform(-max(0,jitter),max(0,jitter)))))
        scheduled = _stamp(current + timedelta(seconds=delay)) if state == "retry_wait" else stamp
        error_class = type(error).__name__ if isinstance(error, Exception) else "TaskError"
        message = str(error)[:1000]
        conn.execute("""UPDATE agent_tasks SET state=?,scheduled_at=?,lease_owner=NULL,lease_token=NULL,
            lease_until=NULL,error_class=?,error_message=?,updated_at=?,completed_at=?
            WHERE task_id=? AND lease_owner=? AND lease_token=?""",
            (state,scheduled,error_class,message,stamp,stamp if state=="dead_letter" else None,
             task_id,worker_id,lease_token))
        conn.execute("""UPDATE agent_task_attempts SET state=?,finished_at=?,error_class=?,error_message=?
            WHERE task_id=? AND attempt_number=? AND lease_token=?""",
            (state,stamp,error_class,message,task_id,attempts,lease_token))
    return {"task_id":task_id,"state":state,"attempts":attempts,"retry_at":scheduled if state=="retry_wait" else None}


def recover_expired_leases(database_path, *, now: datetime | None = None, limit: int = 500) -> dict:
    """Return abandoned leases to retry or dead-letter after worker/process loss."""
    current = now or utc_now()
    stamp = _stamp(current)
    recovered = dead = 0
    with db.connect(database_path) as conn:
        if getattr(conn,"is_postgres",False):
            rows = conn.execute("""WITH expired AS (
                SELECT task_id FROM agent_tasks WHERE state IN ('leased','running')
                  AND lease_until<=? ORDER BY lease_until LIMIT ? FOR UPDATE SKIP LOCKED
            )
            UPDATE agent_tasks t SET state=CASE WHEN t.attempts>=t.max_attempts THEN 'dead_letter' ELSE 'retry_wait' END,
                scheduled_at=?,lease_owner=NULL,lease_token=NULL,lease_until=NULL,
                error_class='LeaseExpired',error_message='Worker lease expired; task recovered',
                completed_at=CASE WHEN t.attempts>=t.max_attempts THEN ? ELSE NULL END,updated_at=?
            FROM expired WHERE t.task_id=expired.task_id RETURNING t.task_id,t.state,t.attempts""",
            (stamp,max(1,min(2000,limit)),stamp,stamp,stamp)).fetchall()
        else:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("""SELECT task_id,attempts,max_attempts FROM agent_tasks
                WHERE state IN ('leased','running') AND lease_until<=?
                ORDER BY lease_until LIMIT ?""",(stamp,max(1,min(2000,limit)))).fetchall()
            for row in rows:
                state = "dead_letter" if int(row["attempts"]) >= int(row["max_attempts"]) else "retry_wait"
                conn.execute("""UPDATE agent_tasks SET state=?,scheduled_at=?,lease_owner=NULL,lease_token=NULL,
                    lease_until=NULL,error_class='LeaseExpired',error_message='Worker lease expired; task recovered',
                    completed_at=?,updated_at=? WHERE task_id=?""",
                    (state,stamp,stamp if state=="dead_letter" else None,stamp,row["task_id"]))
                rows_state = {"state":state}
                rows_state["task_id"] = row["task_id"]
                rows_state["attempts"] = row["attempts"]
                # sqlite path uses the same summary structure below
                if state == "dead_letter": dead += 1
                else: recovered += 1
        if getattr(conn,"is_postgres",False):
            for row in rows:
                if row["state"] == "dead_letter": dead += 1
                else: recovered += 1
    return {"recovered":recovered,"dead_lettered":dead}


def cancel_task(database_path, task_id: str, *, reason: str = "Cancelled by operator") -> bool:
    stamp = _stamp()
    with db.connect(database_path) as conn:
        cur = conn.execute("""UPDATE agent_tasks SET state='cancelled',lease_owner=NULL,lease_token=NULL,
            lease_until=NULL,error_class='Cancelled',error_message=?,completed_at=?,updated_at=?
            WHERE task_id=? AND state IN ('queued','retry_wait','leased','running')""",
            (reason[:500],stamp,stamp,task_id))
    return cur.rowcount > 0


def record_inbox_event(database_path, consumer_name: str, event_id: str,
                       *, received_at: datetime | None = None) -> bool:
    """Return True only for the first delivery of an event to this consumer."""
    ensure_agent_control_plane_schema(database_path)
    with db.connect(database_path) as conn:
        cur = conn.execute("""INSERT INTO agent_inbox_events(consumer_name,event_id,received_at)
            VALUES(?,?,?) ON CONFLICT(consumer_name,event_id) DO NOTHING""",
            (consumer_name,event_id,_stamp(received_at)))
    return cur.rowcount > 0


def list_tasks(database_path, *, state: str | None = None, limit: int = 100) -> list[dict]:
    ensure_agent_control_plane_schema(database_path)
    limit = max(1,min(500,int(limit)))
    with db.connect(database_path) as conn:
        if state and state not in TASK_STATES:
            raise ValueError("Unsupported task state")
        if state:
            rows = conn.execute("SELECT * FROM agent_tasks WHERE state=? ORDER BY created_at DESC LIMIT ?",(state,limit)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM agent_tasks ORDER BY created_at DESC LIMIT ?",(limit,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json") or "{}")
        if item.get("result_json"):
            item["result"] = json.loads(item.pop("result_json"))
        else:
            item.pop("result_json",None)
        result.append(item)
    return result


def run_worker_once(database_path, worker_id: str, handlers: dict[str, Callable],
                    *, queue_class: str = "default", limit: int = 1,
                    lease_seconds: int = 90) -> dict:
    """Execute one bounded batch. Handler keys are task_type values."""
    recovery = recover_expired_leases(database_path)
    tasks = claim_tasks(database_path,worker_id,queue_class=queue_class,limit=limit,lease_seconds=lease_seconds)
    succeeded = failed = unhandled = 0
    for task in tasks:
        handler = handlers.get(task["task_type"])
        if handler is None:
            fail_task(database_path,task["task_id"],worker_id,task["lease_token"],
                      f"No handler registered for task type {task['task_type']}",retryable=False)
            unhandled += 1
            continue
        heartbeat_stop = threading.Event()
        def keep_lease_alive():
            interval = max(5, lease_seconds // 3)
            while not heartbeat_stop.wait(interval):
                if not heartbeat_task(database_path,task["task_id"],worker_id,
                                      task["lease_token"],lease_seconds=lease_seconds):
                    return
        heartbeat_thread = threading.Thread(target=keep_lease_alive,daemon=True)
        heartbeat_thread.start()
        try:
            output = handler(task["payload"])
            if not isinstance(output,dict):
                raise TypeError("Agent task handlers must return a JSON object")
            if not complete_task(database_path,task["task_id"],worker_id,task["lease_token"],output):
                failed += 1
            else:
                succeeded += 1
        except Exception as exc:
            fail_task(database_path,task["task_id"],worker_id,task["lease_token"],exc,retryable=True)
            failed += 1
        finally:
            heartbeat_stop.set()
            heartbeat_thread.join(timeout=2)
    return {"claimed":len(tasks),"succeeded":succeeded,"failed":failed,
            "unhandled":unhandled,"recovery":recovery}


def register_core_agents(database_path) -> list[dict]:
    """Register versioned logical specialist definitions; execution handlers are wired separately."""
    definitions = [
        ("exam-intelligence", "1.0.0", "Official examination notices, calendars and deadlines"),
        ("syllabus-intelligence", "1.0.0", "Official syllabus monitoring and version proposals"),
        ("source-acquisition", "1.0.0", "Rights-aware official source discovery and acquisition"),
        ("pyq-intelligence", "1.0.0", "PYQ discovery, extraction and automatic classification"),
        ("current-affairs", "1.0.0", "Current-affairs ingestion, relevance and editions"),
        ("knowledge-index", "1.0.0", "Evidence-backed knowledge indexing and refresh"),
        ("study-material", "1.0.0", "Source-grounded study material generation"),
        ("assessment", "1.0.0", "Practice and assessment generation and evaluation"),
        ("notification", "1.0.0", "Candidate notification and delivery"),
    ]
    return [register_agent(database_path, agent_id, version, description)
            for agent_id, version, description in definitions]


def upsert_recurring_schedule(database_path, *, schedule_id: str, agent_id: str,
                              agent_version: str, task_type: str,
                              interval_seconds: int, payload: dict | None = None,
                              queue_class: str = "default", priority: int = 0,
                              first_run_at: datetime | None = None,
                              enabled: bool = True) -> dict:
    """Persist a recurring workflow definition; changing interval preserves next-run cursor."""
    if not schedule_id.strip() or not 10 <= int(interval_seconds) <= 31_536_000:
        raise ValueError("schedule_id is required and interval must be 10 seconds to one year")
    ensure_agent_control_plane_schema(database_path)
    stamp = _stamp()
    with db.connect(database_path) as conn:
        agent = conn.execute("SELECT version,enabled FROM agent_registry WHERE agent_id=?", (agent_id,)).fetchone()
        if not agent or not bool(agent["enabled"]) or str(agent["version"]) != agent_version:
            raise ValueError("Schedule requires an enabled agent at the registered version")
        conn.execute("""INSERT INTO agent_schedules(
            schedule_id,agent_id,agent_version,task_type,payload_json,interval_seconds,
            queue_class,priority,enabled,next_run_at,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(schedule_id) DO UPDATE SET agent_id=excluded.agent_id,
              agent_version=excluded.agent_version,task_type=excluded.task_type,
              payload_json=excluded.payload_json,interval_seconds=excluded.interval_seconds,
              queue_class=excluded.queue_class,priority=excluded.priority,
              enabled=excluded.enabled,updated_at=excluded.updated_at""",
            (schedule_id,agent_id,agent_version,task_type,_json(payload or {}),
             int(interval_seconds),queue_class,int(priority),int(enabled),
             _stamp(first_run_at or utc_now()),stamp,stamp))
        row=conn.execute("SELECT schedule_id,next_run_at,enabled FROM agent_schedules WHERE schedule_id=?",
                         (schedule_id,)).fetchone()
    return dict(row)


def enqueue_due_schedules(database_path, *, now: datetime | None = None,
                          limit: int = 100) -> dict:
    """Turn due recurring definitions into durable tasks and advance cursors atomically."""
    ensure_agent_control_plane_schema(database_path)
    current=now or utc_now()
    stamp=_stamp(current)
    enqueued=deduplicated=0
    with db.connect(database_path) as conn:
        if getattr(conn,"is_postgres",False):
            rows=conn.execute("""SELECT * FROM agent_schedules WHERE enabled=1 AND next_run_at<=?
                ORDER BY next_run_at LIMIT ? FOR UPDATE SKIP LOCKED""",
                (stamp,max(1,min(500,int(limit))))).fetchall()
        else:
            conn.execute("BEGIN IMMEDIATE")
            rows=conn.execute("""SELECT * FROM agent_schedules WHERE enabled=1 AND next_run_at<=?
                ORDER BY next_run_at LIMIT ?""",(stamp,max(1,min(500,int(limit))))).fetchall()
        for row in rows:
            scheduled=datetime.fromisoformat(row["next_run_at"])
            bucket=scheduled.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S")
            task_id=str(uuid.uuid4())
            event_id=str(uuid.uuid4())
            cursor=conn.execute("""INSERT INTO agent_tasks(
                task_id,scope,agent_id,agent_version,task_type,payload_json,
                idempotency_key,priority,queue_class,state,scheduled_at,max_attempts,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?, ?,?,'queued',?,5,?,?)
                ON CONFLICT(scope,agent_id,task_type,idempotency_key) DO NOTHING""",
                (task_id,"global",row["agent_id"],row["agent_version"],row["task_type"],
                 row["payload_json"],f"schedule:{row['schedule_id']}:{bucket}",
                 row["priority"],row["queue_class"],stamp,stamp,stamp))
            if cursor.rowcount:
                enqueued+=1
                conn.execute("""INSERT INTO agent_outbox_events
                    (event_id,aggregate_id,event_type,schema_version,payload_json,created_at)
                    VALUES(?,?,'agent.task.enqueued',1,?,?)""",
                    (event_id,task_id,_json({"task_id":task_id,"schedule_id":row["schedule_id"],
                                             "task_type":row["task_type"]}),stamp))
            else:
                deduplicated+=1
            next_run=scheduled+timedelta(seconds=int(row["interval_seconds"]))
            if next_run<=current:
                missed=int((current-next_run).total_seconds()//int(row["interval_seconds"]))+1
                next_run+=timedelta(seconds=missed*int(row["interval_seconds"]))
            conn.execute("""UPDATE agent_schedules SET next_run_at=?,last_enqueued_at=?,updated_at=?
                WHERE schedule_id=?""",(_stamp(next_run),stamp,stamp,row["schedule_id"]))
    return {"due_schedules":len(rows),"enqueued":enqueued,"deduplicated":deduplicated}


def dispatch_outbox_events(database_path, consumers: dict[str, Callable],
                           *, limit: int = 100) -> dict:
    """Deliver pending events at least once with concurrent dispatcher row locking.

    Consumers must make external side effects idempotent: a process can crash after
    an external side effect and before the database transaction commits.
    """
    ensure_agent_control_plane_schema(database_path)
    delivered=unhandled=0
    with db.connect(database_path) as conn:
        if getattr(conn,"is_postgres",False):
            rows=conn.execute("""SELECT * FROM agent_outbox_events WHERE published_at IS NULL
                ORDER BY created_at,id LIMIT ? FOR UPDATE SKIP LOCKED""",
                (max(1,min(500,int(limit))),)).fetchall()
        else:
            conn.execute("BEGIN IMMEDIATE")
            rows=conn.execute("""SELECT * FROM agent_outbox_events WHERE published_at IS NULL
                ORDER BY created_at,id LIMIT ?""",(max(1,min(500,int(limit))),)).fetchall()
        for row in rows:
            payload=json.loads(row["payload_json"] or "{}")
            event={"event_id":row["event_id"],"event_type":row["event_type"],
                   "aggregate_id":row["aggregate_id"],"schema_version":row["schema_version"],
                   "payload":payload}
            handler=consumers.get(row["event_type"])
            if handler is None:
                unhandled+=1
                continue
            try:
                # Transaction-aware consumers can persist their receipt using this
                # dispatch transaction. This avoids opening a second SQLite
                # connection while BEGIN IMMEDIATE holds the database write lock.
                if "connection" in inspect.signature(handler).parameters:
                    handler(event, connection=conn)
                else:
                    handler(event)
            except Exception as exc:
                conn.execute("""UPDATE agent_outbox_events SET publish_attempts=publish_attempts+1,
                    last_error=? WHERE event_id=?""",(str(exc)[:1000],row["event_id"]))
                continue
            conn.execute("""UPDATE agent_outbox_events SET published_at=?,publish_attempts=publish_attempts+1,
                last_error='' WHERE event_id=? AND published_at IS NULL""",(_stamp(),row["event_id"]))
            delivered+=1
    return {"delivered":delivered,"unhandled":unhandled}


def agent_control_plane_status(database_path) -> dict:
    ensure_agent_control_plane_schema(database_path)
    with db.connect(database_path) as conn:
        states=conn.execute("SELECT state,COUNT(*) AS count FROM agent_tasks GROUP BY state").fetchall()
        agents=conn.execute("""SELECT r.agent_id,r.version,r.enabled,COUNT(t.task_id) AS task_count
            FROM agent_registry r LEFT JOIN agent_tasks t ON t.agent_id=r.agent_id
            GROUP BY r.agent_id,r.version,r.enabled ORDER BY r.agent_id""").fetchall()
        pending_outbox=conn.execute("SELECT COUNT(*) AS count FROM agent_outbox_events WHERE published_at IS NULL").fetchone()
        due_schedules=conn.execute("SELECT COUNT(*) AS count FROM agent_schedules WHERE enabled=1 AND next_run_at<=?",(_stamp(),)).fetchone()
    return {
        "task_counts":{row["state"]:int(row["count"]) for row in states},
        "agents":[dict(row) for row in agents],
        "pending_outbox":int(pending_outbox["count"]),
        "due_schedules":int(due_schedules["count"]),
    }
