import sys
from pathlib import Path

from gct_multiplicity_lab.runner import (
    RunnerStore,
    execute_job,
    execute_job_live,
    render_dashboard,
    submit_job,
)


def test_runner_submits_executes_and_renders_dashboard(tmp_path: Path) -> None:
    job = submit_job(
        root=tmp_path,
        kind="smoke",
        mode="strict",
        name="smoke-job",
        command=[sys.executable, "-c", "print('runner-ok')"],
        metadata={"purpose": "test"},
        cwd=tmp_path,
    )

    completed = execute_job(tmp_path, job.job_id)
    assert completed.status == "finished"
    assert completed.active_log_path is not None
    assert Path(completed.active_log_path).exists()
    assert "runner-ok" in Path(completed.active_log_path).read_text(encoding="utf-8")

    dashboard_path = render_dashboard(tmp_path, output_path=tmp_path / "dashboard.html")
    assert dashboard_path.exists()
    dashboard_text = dashboard_path.read_text(encoding="utf-8")
    assert job.job_id in dashboard_text
    assert "finished" in dashboard_text

    store = RunnerStore(tmp_path)
    try:
        rows = store.list()
        assert len(rows) == 1
        assert rows[0].status == "finished"
    finally:
        store.close()


def test_execute_job_live_prints_summary_and_saved_paths(tmp_path: Path, capsys) -> None:
    report_path = tmp_path / "report.md"
    json_path = tmp_path / "result.json"
    command = [
        sys.executable,
        "-c",
        (
            "print('working...');"
            f"print({{'report': r'{report_path}', 'json': r'{json_path}'}})"
        ),
    ]
    job = submit_job(
        root=tmp_path,
        kind="smoke",
        mode="strict",
        name="live-job",
        command=command,
        metadata={"purpose": "test", "report_path": str(report_path)},
        cwd=tmp_path,
    )

    completed = execute_job_live(tmp_path, job.job_id)
    output = capsys.readouterr().out

    assert completed.status == "finished"
    assert "=== STARTING GCT JOB ===" in output
    assert "=== JOB FINISHED ===" in output
    assert "Saved results:" in output
    assert str(report_path) in output
    assert str(json_path) in output
