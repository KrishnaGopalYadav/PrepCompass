from app.staging_supervisor import build_process_specs, wait_for_api_ready


def test_staging_supervisor_runs_api_scheduler_and_one_worker(monkeypatch):
    monkeypatch.setenv("PORT", "8123")
    specs = build_process_specs()

    assert [item[0] for item in specs] == ["api", "agent-scheduler", "agent-worker"]
    api_command = specs[0][1]
    assert api_command[api_command.index("--port") + 1] == "8123"
    assert specs[1][2] == {"AGENT_WORKER_MODE": "scheduler"}
    assert specs[2][2] == {"AGENT_WORKER_MODE": "worker"}
    assert specs[0][2] == {}


def test_staging_supervisor_bounds_port_and_defaults_to_8000(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)
    assert build_process_specs()[0][1][-1] == "8000"

    monkeypatch.setenv("PORT", "999999")
    assert build_process_specs()[0][1][-1] == "65535"


class _HealthyResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class _RunningProcess:
    def poll(self):
        return None


def test_staging_supervisor_waits_for_api_health_before_workers():
    calls = []

    def opener(url, timeout):
        calls.append((url, timeout))
        return _HealthyResponse()

    wait_for_api_ready(_RunningProcess(), "8123", opener=opener)
    assert calls == [("http://127.0.0.1:8123/api/health", 2)]


def test_staging_supervisor_fails_if_api_exits_before_ready():
    class _ExitedProcess:
        def poll(self):
            return 1

    try:
        wait_for_api_ready(_ExitedProcess(), "8000", opener=lambda *args, **kwargs: None)
    except RuntimeError as exc:
        assert "exited before readiness" in str(exc)
    else:
        raise AssertionError("Expected API readiness failure")


def test_staging_supervisor_creates_volume_directories(tmp_path, monkeypatch):
    from app.staging_supervisor import ensure_data_directories

    data_root = tmp_path / "persistent-data"
    documents = data_root / "documents"
    monkeypatch.setenv("PREPCOMPASS_DATA_ROOT", str(data_root))
    monkeypatch.setenv("PREPCOMPASS_DOCUMENTS_PATH", str(documents))

    ensure_data_directories()

    assert data_root.is_dir()
    assert documents.is_dir()
    assert (data_root / "backups").is_dir()
    assert (data_root / "reports").is_dir()
