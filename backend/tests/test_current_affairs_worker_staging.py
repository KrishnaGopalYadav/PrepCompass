from app import current_affairs_worker as worker


def test_scheduler_mode_does_not_run_worker_schema_initializers(monkeypatch):
    calls = []
    monkeypatch.setenv("AGENT_WORKER_MODE", "scheduler")
    monkeypatch.setattr(worker.signal, "signal", lambda *_args: None)
    monkeypatch.setattr(worker, "ensure_agent_control_plane_schema", lambda _db: calls.append("control-plane"))
    monkeypatch.setattr(worker, "register_core_agents", lambda _db: calls.append("register"))
    monkeypatch.setattr(worker, "run_durable_scheduler", lambda: calls.append("scheduler"))

    def unexpected_schema_init(_db):
        raise AssertionError("scheduler must not initialize worker-owned schemas")

    for name in (
        "ensure_current_affairs_schema",
        "ensure_exam_intelligence_schema",
        "ensure_notifications_schema",
        "ensure_resource_schema",
        "ensure_stage2_schema",
        "ensure_document_pipeline_schema",
        "ensure_source_acquisition_schema",
        "ensure_source_pdf_schema",
        "ensure_syllabus_monitor_schema",
        "ensure_knowledge_schema",
        "ensure_topic_material_schema",
        "ensure_practice_material_schema",
    ):
        monkeypatch.setattr(worker, name, unexpected_schema_init)

    worker.main()

    assert calls == ["control-plane", "register", "scheduler"]


def test_feed_poll_preserves_source_error_details(monkeypatch):
    recorded = []
    monkeypatch.setattr(worker, "list_sources", lambda _db: [{
        "id": 7, "source_key": "pib_press_releases", "enabled": True, "has_feed": True,
    }])
    monkeypatch.setattr(worker, "ingest_source", lambda *_args: {
        "status": "failed", "discovered": 0, "new_items": 0,
        "error": "TLS certificate verification failed",
    })
    monkeypatch.setattr(worker, "record_job", lambda *args: recorded.append(args))

    result = worker.run_feed_poll("unused-db")

    assert result["status"] == "failed"
    assert result["errors"] == [
        "pib_press_releases: TLS certificate verification failed"
    ]
    assert recorded and "TLS certificate verification failed" in recorded[0][-1]
