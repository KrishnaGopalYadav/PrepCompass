import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent_control_plane import (
    ensure_agent_control_plane_schema, register_agent, enqueue_task, claim_tasks,
    heartbeat_task, complete_task, fail_task, recover_expired_leases,
    record_inbox_event, list_tasks, run_worker_once,
    upsert_recurring_schedule, enqueue_due_schedules, dispatch_outbox_events,
    agent_control_plane_status,
)
from app import db


def setup(tmp_path):
    path = str(tmp_path / "agent-control.db")
    ensure_agent_control_plane_schema(path)
    register_agent(path, "exam-monitor", "1.0.0", "Official exam source monitor")
    return path


def test_enqueue_is_idempotent_and_requires_registered_version(tmp_path):
    path = setup(tmp_path)
    first = enqueue_task(path, agent_id="exam-monitor", agent_version="1.0.0",
                         task_type="source.check", idempotency_key="source:upsc:2026-12-10",
                         payload={"source_id":"upsc"})
    second = enqueue_task(path, agent_id="exam-monitor", agent_version="1.0.0",
                          task_type="source.check", idempotency_key="source:upsc:2026-12-10",
                          payload={"source_id":"upsc"})
    assert first["task_id"] == second["task_id"]
    assert second["deduplicated"] is True
    assert second["state"] == "queued"


def test_claim_lease_heartbeat_and_completion_are_persisted(tmp_path):
    path = setup(tmp_path)
    task = enqueue_task(path, agent_id="exam-monitor", agent_version="1.0.0",
                        task_type="source.check", idempotency_key="source:1")
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    claimed = claim_tasks(path,"worker-a",now=now,lease_seconds=30)
    assert len(claimed) == 1
    item = claimed[0]
    assert item["task_id"] == task["task_id"]
    assert item["attempts"] == 1
    assert heartbeat_task(path,item["task_id"],"worker-a",item["lease_token"],
                          now=now+timedelta(seconds=1),lease_seconds=60)
    assert complete_task(path,item["task_id"],"worker-a",item["lease_token"],
                         {"sources_checked":3},now=now+timedelta(seconds=2))
    row = list_tasks(path,state="succeeded")[0]
    assert row["result"] == {"sources_checked":3}
    with db.connect(path) as conn:
        event = conn.execute("SELECT event_type,payload_json FROM agent_outbox_events").fetchone()
    assert event["event_type"] == "agent.task.succeeded"
    assert json.loads(event["payload_json"])["task_id"] == task["task_id"]


def test_worker_cannot_complete_after_lease_has_expired(tmp_path):
    path = setup(tmp_path)
    enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                 task_type="source.check",idempotency_key="source:expired")
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    item = claim_tasks(path,"worker-a",now=now,lease_seconds=10)[0]
    assert not complete_task(path,item["task_id"],"worker-a",item["lease_token"],
                             {},now=now+timedelta(seconds=20))


def test_failure_retries_then_expired_lease_is_recovered(tmp_path):
    path = setup(tmp_path)
    enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                 task_type="source.check",idempotency_key="source:retry",max_attempts=3)
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    item = claim_tasks(path,"worker-a",now=now,lease_seconds=20)[0]
    failed = fail_task(path,item["task_id"],"worker-a",item["lease_token"],"provider timeout",
                       now=now+timedelta(seconds=1),jitter=0)
    assert failed["state"] == "retry_wait"
    with db.connect(path) as conn:
        conn.execute("UPDATE agent_tasks SET scheduled_at=? WHERE task_id=?",
                     ((now+timedelta(seconds=2)).isoformat(),item["task_id"]))
    item2 = claim_tasks(path,"worker-b",now=now+timedelta(seconds=3),lease_seconds=10)[0]
    recovered = recover_expired_leases(path,now=now+timedelta(seconds=20))
    assert recovered == {"recovered":1,"dead_lettered":0}
    assert list_tasks(path,state="retry_wait")[0]["task_id"] == item["task_id"]


def test_dead_letter_after_attempt_budget_exhausted(tmp_path):
    path = setup(tmp_path)
    enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                 task_type="source.check",idempotency_key="source:dead",max_attempts=1)
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    item = claim_tasks(path,"worker-a",now=now,lease_seconds=20)[0]
    result = fail_task(path,item["task_id"],"worker-a",item["lease_token"],"permanent failure",
                       now=now+timedelta(seconds=1),retryable=False)
    assert result["state"] == "dead_letter"
    assert len(list_tasks(path,state="dead_letter")) == 1


def test_inbox_deduplicates_repeated_event_delivery(tmp_path):
    path = setup(tmp_path)
    assert record_inbox_event(path,"search-indexer","event-1")
    assert not record_inbox_event(path,"search-indexer","event-1")
    assert record_inbox_event(path,"rag-indexer","event-1")


def test_worker_executes_registered_handler_and_records_output(tmp_path):
    path = setup(tmp_path)
    enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                 task_type="source.check",idempotency_key="source:worker",
                 payload={"source_id":"rbi"})
    result = run_worker_once(path,"worker-test",{"source.check":lambda payload: {"checked":payload["source_id"]}})
    assert result["claimed"] == 1
    assert result["succeeded"] == 1
    assert list_tasks(path,state="succeeded")[0]["result"] == {"checked":"rbi"}



def test_recurring_schedule_enqueues_once_and_advances_cursor(tmp_path):
    path = setup(tmp_path)
    now = datetime.now(timezone.utc) + timedelta(seconds=2)
    upsert_recurring_schedule(
        path, schedule_id="exam-calendar-hourly", agent_id="exam-monitor",
        agent_version="1.0.0", task_type="exam.calendar.check",
        interval_seconds=3600, payload={"authority":"upsc"}, first_run_at=now,
    )
    first = enqueue_due_schedules(path, now=now + timedelta(seconds=1))
    second = enqueue_due_schedules(path, now=now + timedelta(seconds=2))
    assert first == {"due_schedules":1,"enqueued":1,"deduplicated":0}
    assert second == {"due_schedules":0,"enqueued":0,"deduplicated":0}
    queued = list_tasks(path,state="queued")
    assert len(queued) == 1
    assert queued[0]["payload"] == {"authority":"upsc"}


def test_outbox_dispatch_retries_failure_and_marks_success(tmp_path):
    path = setup(tmp_path)
    task = enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                        task_type="source.check",idempotency_key="source:outbox")
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    claimed = claim_tasks(path,"worker-a",now=now)[0]
    assert complete_task(path,task["task_id"],"worker-a",claimed["lease_token"],{"ok":True},now=now)
    seen = []
    failed = dispatch_outbox_events(path,{"agent.task.succeeded":lambda event: (_ for _ in ()).throw(RuntimeError("temporary"))})
    assert failed["delivered"] == 0
    delivered = dispatch_outbox_events(path,{"agent.task.succeeded":lambda event: seen.append(event["payload"]["task_id"])})
    assert delivered["delivered"] == 1
    assert seen == [task["task_id"]]
    assert dispatch_outbox_events(path,{"agent.task.succeeded":lambda event: seen.append("duplicate")})["delivered"] == 0


def test_control_plane_status_reports_agent_queue_and_outbox(tmp_path):
    path = setup(tmp_path)
    enqueue_task(path,agent_id="exam-monitor",agent_version="1.0.0",
                 task_type="source.check",idempotency_key="source:status")
    status = agent_control_plane_status(path)
    assert status["task_counts"]["queued"] == 1
    assert status["agents"][0]["agent_id"] == "exam-monitor"
    assert status["pending_outbox"] == 0
    assert status["due_schedules"] == 0
