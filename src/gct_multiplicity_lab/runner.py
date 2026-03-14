from __future__ import annotations

import ast
import html
import json
import os
import select
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config_loader import load_scan_config
from .experiment_io import hash_payload, json_safe, save_json_atomic, save_text_atomic


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _runner_root(root: Path) -> Path:
    return root / "data" / "runner"


def _runner_db(root: Path) -> Path:
    return _runner_root(root) / "runner.sqlite3"


def _job_dir(root: Path, job_id: str) -> Path:
    return _runner_root(root) / "jobs" / job_id


def _discord_webhook_path(root: Path) -> Path:
    return _runner_root(root) / "discord_webhook_url.txt"


@dataclass(frozen=True)
class RunnerJob:
    job_id: str
    kind: str
    mode: str
    status: str
    name: str
    cwd: str
    command: tuple[str, ...]
    manifest_hash: str
    manifest_path: str
    attempt_count: int
    active_log_path: str | None
    active_result_path: str | None
    created_at: str
    updated_at: str
    started_at: str | None
    finished_at: str | None
    error_text: str | None
    summary_json: dict[str, Any]


class RunnerStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.db_path = _runner_db(root)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._ensure_schema()

    def close(self) -> None:
        self.conn.close()

    def _ensure_schema(self) -> None:
        self.conn.execute(
            """
            create table if not exists runner_jobs (
                job_id text primary key,
                kind text not null,
                mode text not null,
                status text not null,
                name text not null,
                cwd text not null,
                command_json text not null,
                manifest_hash text not null,
                manifest_path text not null,
                attempt_count integer not null default 0,
                active_log_path text,
                active_result_path text,
                created_at text not null,
                updated_at text not null,
                started_at text,
                finished_at text,
                error_text text,
                summary_json text not null default '{}'
            );
            """
        )
        self.conn.commit()

    def submit(
        self,
        *,
        kind: str,
        mode: str,
        name: str,
        cwd: Path,
        command: list[str],
        metadata: dict[str, Any],
    ) -> RunnerJob:
        created_at = _now()
        manifest = {
            "kind": kind,
            "mode": mode,
            "name": name,
            "cwd": str(cwd),
            "command": command,
            "metadata": metadata,
            "strict": mode == "strict",
            "allow_adaptive": mode != "strict",
            "created_at": created_at,
        }
        manifest_hash = hash_payload(manifest)
        job_id = f"job-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
        manifest_path = _job_dir(self.root, job_id) / "manifest.json"
        save_json_atomic(manifest_path, manifest)
        self.conn.execute(
            """
            insert into runner_jobs (
                job_id, kind, mode, status, name, cwd, command_json,
                manifest_hash, manifest_path, attempt_count, active_log_path,
                active_result_path, created_at, updated_at, summary_json
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                kind,
                mode,
                "queued",
                name,
                str(cwd),
                json.dumps(command),
                manifest_hash,
                str(manifest_path),
                0,
                None,
                None,
                created_at,
                created_at,
                json.dumps(
                    {
                        "metadata": metadata,
                        "strict": mode == "strict",
                        "allow_adaptive": mode != "strict",
                    }
                ),
            ),
        )
        self.conn.commit()
        return self.get(job_id)

    def get(self, job_id: str) -> RunnerJob:
        row = self.conn.execute(
            "select * from runner_jobs where job_id = ?",
            (job_id,),
        ).fetchone()
        if row is None:
            raise KeyError(job_id)
        return RunnerJob(
            job_id=row["job_id"],
            kind=row["kind"],
            mode=row["mode"],
            status=row["status"],
            name=row["name"],
            cwd=row["cwd"],
            command=tuple(json.loads(row["command_json"])),
            manifest_hash=row["manifest_hash"],
            manifest_path=row["manifest_path"],
            attempt_count=int(row["attempt_count"]),
            active_log_path=row["active_log_path"],
            active_result_path=row["active_result_path"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            error_text=row["error_text"],
            summary_json=json.loads(row["summary_json"] or "{}"),
        )

    def list(self) -> list[RunnerJob]:
        rows = self.conn.execute(
            "select * from runner_jobs order by created_at desc"
        ).fetchall()
        return [self.get(str(row["job_id"])) for row in rows]

    def next_queued_job_id(self) -> str | None:
        row = self.conn.execute(
            "select job_id from runner_jobs where status = 'queued' order by created_at asc limit 1"
        ).fetchone()
        return None if row is None else str(row["job_id"])

    def mark_running(self, job_id: str, *, attempt_count: int, log_path: Path, result_path: Path) -> None:
        now = _now()
        self.conn.execute(
            """
            update runner_jobs
            set status = 'running',
                attempt_count = ?,
                active_log_path = ?,
                active_result_path = ?,
                started_at = ?,
                updated_at = ?,
                finished_at = null,
                error_text = null
            where job_id = ?
            """,
            (attempt_count, str(log_path), str(result_path), now, now, job_id),
        )
        self.conn.commit()

    def mark_finished(self, job_id: str, *, summary: dict[str, Any]) -> None:
        now = _now()
        self.conn.execute(
            """
            update runner_jobs
            set status = 'finished',
                updated_at = ?,
                finished_at = ?,
                error_text = null,
                summary_json = ?
            where job_id = ?
            """,
            (now, now, json.dumps(json_safe(summary)), job_id),
        )
        self.conn.commit()

    def mark_failed(self, job_id: str, *, error_text: str, summary: dict[str, Any]) -> None:
        now = _now()
        self.conn.execute(
            """
            update runner_jobs
            set status = 'failed',
                updated_at = ?,
                finished_at = ?,
                error_text = ?,
                summary_json = ?
            where job_id = ?
            """,
            (now, now, error_text, json.dumps(json_safe(summary)), job_id),
        )
        self.conn.commit()

    def requeue(self, job_id: str) -> RunnerJob:
        job = self.get(job_id)
        if job.status not in {"failed", "finished"}:
            raise ValueError(f"Job {job_id} is not resumable from status {job.status}.")
        now = _now()
        self.conn.execute(
            """
            update runner_jobs
            set status = 'queued',
                updated_at = ?,
                finished_at = null,
                error_text = null
            where job_id = ?
            """,
            (now, job_id),
        )
        self.conn.commit()
        return self.get(job_id)


def _scan_metadata(config_path: Path) -> dict[str, Any]:
    scan_config = load_scan_config(config_path.resolve())
    return {
        "config_path": str(config_path.resolve()),
        "scan_name": scan_config.scan_name,
        "witness_mode": scan_config.witness_mode,
        "database_path": str(scan_config.database_path),
        "report_path": str(scan_config.markdown_report_path),
        "plot_path": str(scan_config.plot_path),
        "config_hash": hash_payload(scan_config),
    }


def build_scan_command(*, python_bin: str, config_path: Path, top_k: int) -> tuple[list[str], dict[str, Any], str]:
    command = [
        python_bin,
        "-m",
        "gct_multiplicity_lab.cli",
        "scan",
        "--config",
        str(config_path.resolve()),
        "--top-k",
        str(top_k),
    ]
    metadata = _scan_metadata(config_path)
    return command, metadata, f"scan:{config_path.name}"


def build_arena_command(
    *,
    python_bin: str,
    config_path: Path,
    run_id: str | None,
    top_families: int,
    stretch_factors: str,
    limit: int,
) -> tuple[list[str], dict[str, Any], str]:
    command = [
        python_bin,
        "-m",
        "gct_multiplicity_lab.cli",
        "arena",
        "--config",
        str(config_path.resolve()),
        "--top-families",
        str(top_families),
        "--stretch-factors",
        stretch_factors,
        "--limit",
        str(limit),
    ]
    if run_id:
        command.extend(["--run-id", run_id])
    metadata = {
        **_scan_metadata(config_path),
        "source_run_id": run_id,
        "top_families": top_families,
        "stretch_factors": stretch_factors,
        "limit": limit,
    }
    return command, metadata, f"arena:{config_path.name}"


def build_ratio_anchor_command(*, python_bin: str) -> tuple[list[str], dict[str, Any], str]:
    command = [python_bin, "-m", "gct_multiplicity_lab.cli", "ratio-anchor-study"]
    metadata = {
        "study": "ratio_anchor",
        "witness_mode": "ratio_growth",
        "report_path": "reports/ratio_anchor_study.md",
    }
    return command, metadata, "ratio-anchor-study"


def build_pocket_map_command(*, python_bin: str) -> tuple[list[str], dict[str, Any], str]:
    command = [python_bin, "-m", "gct_multiplicity_lab.cli", "pocket-map"]
    metadata = {
        "study": "pocket_map",
        "witness_mode": "ratio_growth",
        "front_door": 2,
        "report_path": "reports/two_row_pocket_map.md",
    }
    return command, metadata, "pocket-map"


def build_prediction_study_command(
    *,
    python_bin: str,
    n: int,
    N: int,
    degree: int,
) -> tuple[list[str], dict[str, Any], str]:
    command = [
        python_bin,
        "-m",
        "gct_multiplicity_lab.cli",
        "prediction-study",
        "--n-size",
        str(n),
        "--ambient-n",
        str(N),
        "--degree",
        str(degree),
    ]
    metadata = {
        "study": "prediction_study",
        "witness_mode": "ratio_growth",
        "front_door": 2,
        "report_path": "reports/prediction_study.md",
        "scope_n": n,
        "scope_N": N,
        "scope_degree": degree,
    }
    return command, metadata, f"prediction-study:n{n}-N{N}-d{degree}"


def build_fiber_sweep_command(
    *,
    python_bin: str,
    n: int,
    N: int,
    degree: int,
    k_values: tuple[int, ...] = (1, 2),
    survivor_k_values: tuple[int, ...] = (3, 4, 5),
) -> tuple[list[str], dict[str, Any], str]:
    command = [
        python_bin,
        "-m",
        "gct_multiplicity_lab.cli",
        "fiber-sweep",
        "--n-size",
        str(n),
        "--ambient-n",
        str(N),
        "--degree",
        str(degree),
        "--k-values",
        ",".join(str(value) for value in k_values),
        "--survivor-k-values",
        ",".join(str(value) for value in survivor_k_values),
    ]
    metadata = {
        "study": "fiber_sweep",
        "witness_mode": "ratio_growth",
        "front_door": 2,
        "report_path": "reports/fiber_sweep.md",
        "scope_n": n,
        "scope_N": N,
        "scope_degree": degree,
        "k_values": list(k_values),
        "survivor_k_values": list(survivor_k_values),
    }
    return command, metadata, f"fiber-sweep:n{n}-N{N}-d{degree}"


def build_scoped_pocket_map_command(
    *,
    python_bin: str,
    n: int,
    N: int,
    degrees: tuple[int, ...],
) -> tuple[list[str], dict[str, Any], str]:
    command = [
        python_bin,
        "-m",
        "gct_multiplicity_lab.cli",
        "pocket-map",
        "--n-size",
        str(n),
        "--ambient-n",
        str(N),
        "--degrees",
        ",".join(str(value) for value in degrees),
    ]
    metadata = {
        "study": "pocket_map",
        "witness_mode": "ratio_growth",
        "front_door": 2,
        "report_path": "reports/two_row_pocket_map.md",
        "scope_n": n,
        "scope_N": N,
        "scope_degrees": list(degrees),
    }
    degree_label = "-".join(str(value) for value in degrees)
    return command, metadata, f"pocket-map:n{n}-N{N}-d{degree_label}"


def submit_job(
    *,
    root: Path,
    kind: str,
    mode: str,
    name: str,
    command: list[str],
    metadata: dict[str, Any],
    cwd: Path | None = None,
) -> RunnerJob:
    store = RunnerStore(root)
    try:
        return store.submit(
            kind=kind,
            mode=mode,
            name=name,
            cwd=(cwd or root).resolve(),
            command=command,
            metadata=metadata,
        )
    finally:
        store.close()


def list_jobs(root: Path) -> list[RunnerJob]:
    store = RunnerStore(root)
    try:
        return store.list()
    finally:
        store.close()


def requeue_job(root: Path, job_id: str) -> RunnerJob:
    store = RunnerStore(root)
    try:
        return store.requeue(job_id)
    finally:
        store.close()


def _extract_result_paths_from_log(log_path: str | None) -> list[str]:
    if not log_path:
        return []
    path = Path(log_path)
    if not path.exists():
        return []
    found: list[str] = []
    seen: set[str] = set()
    interesting_keys = {"report", "json", "database", "plot", "dashboard", "log_path", "result_path"}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("{") or not line.endswith("}"):
            continue
        try:
            payload = ast.literal_eval(line)
        except (SyntaxError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        for key in interesting_keys:
            value = payload.get(key)
            if isinstance(value, str) and value and value not in seen:
                seen.add(value)
                found.append(value)
    return found


def collect_result_paths(job: RunnerJob) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    def _add(value: Any) -> None:
        if not isinstance(value, str) or not value:
            return
        if value in seen:
            return
        seen.add(value)
        found.append(value)

    metadata = job.summary_json.get("metadata", {})
    if isinstance(metadata, dict):
        for key in ("report_path", "database_path", "plot_path", "config_path", "manifest_path"):
            value = metadata.get(key)
            if isinstance(value, str) and value and not value.startswith("/"):
                value = str((Path(job.cwd) / value).resolve())
            _add(value)
    _add(job.active_log_path)
    _add(job.active_result_path)
    for value in _extract_result_paths_from_log(job.active_log_path):
        _add(value)
    return found


def _load_discord_webhook(root: Path) -> str | None:
    env_value = os.environ.get("GCT_DISCORD_WEBHOOK_URL")
    if env_value:
        return env_value.strip()
    path = _discord_webhook_path(root)
    if not path.exists():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def _send_discord_notification(root: Path, *, job: RunnerJob, return_code: int) -> None:
    webhook_url = _load_discord_webhook(root)
    if not webhook_url:
        return
    status_emoji = "✅" if return_code == 0 else "❌"
    title = f"{status_emoji} GCT job {job.status}: {job.name}"
    result_paths = collect_result_paths(job)
    result_names = {Path(path).name: path for path in result_paths}

    def _pick_path(*names: str) -> str | None:
        for name in names:
            value = result_names.get(name)
            if value:
                return value
        return None

    def _duration_text() -> str | None:
        if not job.started_at or not job.finished_at:
            return None
        try:
            started = datetime.fromisoformat(job.started_at)
            finished = datetime.fromisoformat(job.finished_at)
        except ValueError:
            return None
        total_seconds = int((finished - started).total_seconds())
        if total_seconds < 0:
            return None
        minutes, seconds = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}h {minutes}m {seconds}s"
        if minutes:
            return f"{minutes}m {seconds}s"
        return f"{seconds}s"

    report_path = _pick_path(
        "prediction_study.md",
        "two_row_pocket_map.md",
        "trimmed_partition_diagnostic.md",
        "ratio_anchor_study.md",
        "arena_report.md",
        "latest_report.md",
    )
    json_path = _pick_path(
        "prediction_study.json",
        "two_row_pocket_map.json",
        "trimmed_partition_diagnostic.json",
        "ratio_anchor_study.json",
    )
    duration_text = _duration_text()
    lines = [
        title,
        f"Job ID: `{job.job_id}`",
        f"Kind: `{job.kind}`",
        f"Mode: `{job.mode}`",
    ]
    if duration_text:
        lines.append(f"Duration: `{duration_text}`")
    if report_path:
        lines.append(f"Report: `{report_path}`")
    if json_path:
        lines.append(f"Data: `{json_path}`")
    if job.active_log_path:
        lines.append(f"Log: `{job.active_log_path}`")
    other_paths = [
        path
        for path in result_paths
        if path not in {report_path, json_path, job.active_log_path, job.active_result_path}
    ]
    if job.active_result_path:
        lines.append(f"Runner result: `{job.active_result_path}`")
    if other_paths:
        lines.append("Other results:")
        lines.extend(f"- `{path}`" for path in other_paths[:4])
    payload = {"content": "\n".join(lines)}
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; GCTRunner/1.0; +https://github.com/aeon0199/gct-multiplicity-lab)",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except (urllib.error.URLError, TimeoutError):
        return


def _execute_job_internal(root: Path, job_id: str, *, stream_output: bool) -> RunnerJob:
    store = RunnerStore(root)
    try:
        job = store.get(job_id)
        if job.status not in {"queued", "failed", "finished"}:
            raise ValueError(f"Job {job_id} cannot run from status {job.status}.")
        attempt = job.attempt_count + 1
        job_dir = _job_dir(root, job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        log_path = job_dir / f"attempt-{attempt}.log"
        result_path = job_dir / f"attempt-{attempt}-result.json"
        store.mark_running(job_id, attempt_count=attempt, log_path=log_path, result_path=result_path)
        command = list(job.command)
        summary = {
            **job.summary_json,
            "attempt": attempt,
            "command": command,
            "cwd": job.cwd,
        }
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{_now()}] starting job {job_id}\n")
            handle.write(f"command: {' '.join(command)}\n")
            handle.write(f"mode: {job.mode}\n")
            handle.flush()
            if stream_output:
                process = subprocess.Popen(
                    command,
                    cwd=job.cwd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                assert process.stdout is not None
                started_monotonic = time.monotonic()
                last_output_monotonic = started_monotonic
                while True:
                    ready, _, _ = select.select([process.stdout], [], [], 15.0)
                    if ready:
                        line = process.stdout.readline()
                        if line:
                            handle.write(line)
                            handle.flush()
                            print(line, end="", flush=True)
                            last_output_monotonic = time.monotonic()
                            continue
                    if process.poll() is not None:
                        trailing = process.stdout.read()
                        if trailing:
                            handle.write(trailing)
                            handle.flush()
                            print(trailing, end="", flush=True)
                        break
                    elapsed = int(time.monotonic() - started_monotonic)
                    quiet_for = int(time.monotonic() - last_output_monotonic)
                    heartbeat = f"[runner] still running... {elapsed}s elapsed, {quiet_for}s since last output\n"
                    handle.write(heartbeat)
                    handle.flush()
                    print(heartbeat, end="", flush=True)
                return_code = process.wait()
            else:
                completed = subprocess.run(
                    command,
                    cwd=job.cwd,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
                return_code = completed.returncode
        result_payload = {
            "job_id": job_id,
            "attempt": attempt,
            "exit_code": return_code,
            "finished_at": _now(),
            "command": command,
            "cwd": job.cwd,
            "log_path": str(log_path),
        }
        save_json_atomic(result_path, result_payload)
        summary["exit_code"] = return_code
        summary["log_path"] = str(log_path)
        summary["result_path"] = str(result_path)
        if return_code == 0:
            store.mark_finished(job_id, summary=summary)
        else:
            store.mark_failed(
                job_id,
                error_text=f"command exited with code {return_code}",
                summary=summary,
            )
        completed_job = store.get(job_id)
        _send_discord_notification(root, job=completed_job, return_code=return_code)
        return completed_job
    finally:
        store.close()


def execute_job(root: Path, job_id: str) -> RunnerJob:
    return _execute_job_internal(root, job_id, stream_output=False)


def execute_job_live(root: Path, job_id: str) -> RunnerJob:
    store = RunnerStore(root)
    try:
        job = store.get(job_id)
    finally:
        store.close()
    print("")
    print("=== STARTING GCT JOB ===")
    print(f"Job ID: {job.job_id}")
    print(f"Name: {job.name}")
    print(f"Kind: {job.kind}")
    print(f"Mode: {job.mode}")
    print(f"Working directory: {job.cwd}")
    print(f"Command: {' '.join(job.command)}")
    print("")
    print("=== LIVE OUTPUT ===")
    completed = _execute_job_internal(root, job_id, stream_output=True)
    print("")
    print("=== JOB FINISHED ===" if completed.status == "finished" else "=== JOB FAILED ===")
    print(f"Job ID: {completed.job_id}")
    print(f"Status: {completed.status}")
    if completed.active_log_path:
        print(f"Log: {completed.active_log_path}")
    if completed.active_result_path:
        print(f"Runner result: {completed.active_result_path}")
    result_paths = collect_result_paths(completed)
    if result_paths:
        print("Saved results:")
        for path in result_paths:
            print(f"  - {path}")
    print("")
    return completed


def execute_next_job(root: Path) -> RunnerJob | None:
    store = RunnerStore(root)
    try:
        job_id = store.next_queued_job_id()
    finally:
        store.close()
    if job_id is None:
        return None
    return execute_job(root, job_id)


def render_dashboard(root: Path, *, output_path: Path | None = None) -> Path:
    jobs = list_jobs(root)
    output = output_path or (root / "reports" / "runner_dashboard.html")
    rows = []
    for job in jobs:
        rows.append(
            "<tr>"
            f"<td>{html.escape(job.job_id)}</td>"
            f"<td>{html.escape(job.kind)}</td>"
            f"<td>{html.escape(job.mode)}</td>"
            f"<td>{html.escape(job.status)}</td>"
            f"<td>{html.escape(job.name)}</td>"
            f"<td>{html.escape(job.created_at)}</td>"
            f"<td>{html.escape(job.started_at or '')}</td>"
            f"<td>{html.escape(job.finished_at or '')}</td>"
            f"<td>{html.escape(job.manifest_hash)}</td>"
            f"<td>{html.escape(job.active_log_path or '')}</td>"
            f"<td>{html.escape(job.active_result_path or '')}</td>"
            "</tr>"
        )
    html_text = "\n".join(
        [
            "<!doctype html>",
            "<html><head><meta charset='utf-8'><title>GCT Runner Dashboard</title>",
            "<style>",
            "body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;}",
            "table{border-collapse:collapse;width:100%;background:white;}",
            "th,td{border:1px solid #cbd5e1;padding:8px;text-align:left;font-size:14px;vertical-align:top;}",
            "th{background:#e2e8f0;}",
            ".meta{margin-bottom:16px;color:#475569;}",
            "</style></head><body>",
            "<h1>GCT Runner Dashboard</h1>",
            f"<p class='meta'>Generated at {_now()} from {_runner_db(root)}</p>",
            "<table>",
            "<thead><tr><th>Job ID</th><th>Kind</th><th>Mode</th><th>Status</th><th>Name</th><th>Created</th><th>Started</th><th>Finished</th><th>Manifest Hash</th><th>Log</th><th>Result</th></tr></thead>",
            "<tbody>",
            *rows,
            "</tbody></table></body></html>",
        ]
    )
    save_text_atomic(output, html_text)
    return output


def default_python_bin() -> str:
    return sys.executable
