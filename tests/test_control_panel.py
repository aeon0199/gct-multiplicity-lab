from pathlib import Path

from gct_multiplicity_lab.control_panel import _dashboard_body, _job_share_body, _shareable_report
from gct_multiplicity_lab.runner import submit_job, execute_job


def test_dashboard_body_contains_runner_forms(tmp_path: Path) -> None:
    (tmp_path / "configs").mkdir(parents=True)
    (tmp_path / "configs" / "tiny_scan.toml").write_text("scan_name = 'x'\n", encoding="utf-8")
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "python").write_text("", encoding="utf-8")

    html = _dashboard_body(tmp_path)

    assert "Run Normal Test" in html
    assert "Run Pocket Test" in html
    assert "Run Ratio Test" in html
    assert "Advanced" in html
    assert "Queue Custom Job" in html
    assert "/action/run-next" in html


def test_shareable_report_prefers_handoff_file(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True)
    handoff = docs / "shareable_ai_handoff.md"
    handoff.write_text("hello handoff", encoding="utf-8")

    text = _shareable_report(tmp_path)

    assert "hello handoff" in text
    assert "shareable_ai_handoff.md" in text


def test_job_share_body_contains_copyable_summary(tmp_path: Path) -> None:
    job = submit_job(
        root=tmp_path,
        kind="smoke",
        mode="strict",
        name="smoke-job",
        command=["/bin/echo", "runner-ok"],
        metadata={"purpose": "test"},
        cwd=tmp_path,
    )
    finished = execute_job(tmp_path, job.job_id)

    html = _job_share_body(tmp_path, finished.job_id)

    assert "Copy Best Summary For AI" in html
    assert "Latest Result:" in html
    assert "Important Log Output:" in html
    assert "runner-ok" in html
