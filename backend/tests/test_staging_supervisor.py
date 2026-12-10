from app.staging_supervisor import build_process_specs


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
