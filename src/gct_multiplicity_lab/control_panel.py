from __future__ import annotations

import html
import json
import shlex
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .runner import (
    build_arena_command,
    build_pocket_map_command,
    build_ratio_anchor_command,
    build_scan_command,
    default_python_bin,
    execute_job,
    execute_next_job,
    list_jobs,
    requeue_job,
    submit_job,
)


def _candidate_python_bins(root: Path) -> list[str]:
    candidates = [
        Path("/Users/joshmalone/miniforge3/envs/gct-sage/bin/python"),
        root / ".venv" / "bin" / "python",
        Path(default_python_bin()),
    ]
    unique: list[str] = []
    for path in candidates:
        text = str(path)
        if text not in unique and Path(path).exists():
            unique.append(text)
    if not unique:
        unique.append(default_python_bin())
    return unique


def _config_options(root: Path) -> list[str]:
    config_dir = root / "configs"
    if not config_dir.exists():
        return []
    return sorted(str(path.relative_to(root)) for path in config_dir.glob("*.toml"))


def _read_text(path: Path) -> str:
    if not path.exists():
        return f"[missing] {path}"
    return path.read_text(encoding="utf-8")


def _shareable_report(root: Path) -> str:
    preferred = [
        root / "docs" / "shareable_ai_handoff.md",
        root / "docs" / "ratio_growth_emergence_update.md",
        root / "docs" / "two_row_pocket_map_initial_findings.md",
    ]
    chunks: list[str] = []
    for path in preferred:
        if path.exists():
            chunks.append(f"# {path.name}\n\n{_read_text(path)}")
    return "\n\n---\n\n".join(chunks) if chunks else "No shareable report files found yet."


def _truncate_log_for_ai(text: str, limit: int = 12000) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    head = cleaned[: limit // 2]
    tail = cleaned[-(limit // 2) :]
    return head + "\n\n...[log truncated]...\n\n" + tail


def _background_run(root: Path, job_id: str) -> None:
    thread = threading.Thread(target=execute_job, args=(root, job_id), daemon=True)
    thread.start()


def _background_run_next(root: Path) -> None:
    thread = threading.Thread(target=execute_next_job, args=(root,), daemon=True)
    thread.start()


def _page(title: str, body: str, *, refresh_seconds: int | None = None) -> str:
    refresh = (
        f"<meta http-equiv='refresh' content='{refresh_seconds}'>" if refresh_seconds is not None else ""
    )
    return "\n".join(
        [
            "<!doctype html>",
            "<html><head><meta charset='utf-8'>",
            refresh,
            f"<title>{html.escape(title)}</title>",
            "<style>",
            ":root{color-scheme:dark;--bg:#07111f;--panel:#0f1b2d;--panel-2:#13233a;--text:#e5eefc;--muted:#8ea3c2;--line:#243751;--accent:#7dd3fc;--button:#1e3a5f;--button-2:#334155;--input:#0b1626;}",
            "body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:radial-gradient(circle at top,#10213a 0%,#07111f 55%,#050b15 100%);color:var(--text);margin:0;padding:20px;}",
            "h1,h2,h3{margin:0 0 12px 0;}",
            ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;align-items:start;}",
            ".card{background:linear-gradient(180deg,var(--panel) 0%,var(--panel-2) 100%);border:1px solid var(--line);border-radius:10px;padding:16px;box-shadow:0 10px 30px rgba(2,6,23,.28);}",
            "table{border-collapse:collapse;width:100%;background:var(--panel);}",
            "th,td{border:1px solid var(--line);padding:8px;text-align:left;font-size:14px;vertical-align:top;}",
            "th{background:#152742;color:#dbeafe;}",
            "label{display:block;font-size:13px;font-weight:600;margin-top:8px;margin-bottom:4px;}",
            "input,select,textarea{width:100%;box-sizing:border-box;padding:8px;border:1px solid var(--line);border-radius:6px;font:inherit;background:var(--input);color:var(--text);}",
            "textarea{min-height:120px;}",
            ".row{display:flex;gap:8px;flex-wrap:wrap;}",
            "button,.button{background:var(--button);color:white;border:1px solid #355985;border-radius:6px;padding:8px 12px;cursor:pointer;text-decoration:none;display:inline-block;}",
            ".button.secondary, button.secondary{background:var(--button-2);border-color:#475569;}",
            ".meta{color:var(--muted);font-size:14px;margin-bottom:16px;}",
            ".muted{color:var(--muted);font-size:13px;}",
            "pre{white-space:pre-wrap;word-break:break-word;background:#08101d;color:#dbeafe;padding:12px;border-radius:8px;overflow:auto;border:1px solid var(--line);}",
            "code{background:#16263d;padding:2px 4px;border-radius:4px;color:#c7e4ff;}",
            ".pill{display:inline-block;padding:2px 8px;border-radius:999px;background:#16263d;font-size:12px;color:#dbeafe;}",
            "a{color:var(--accent);}",
            "</style></head><body>",
            body,
            "</body></html>",
        ]
    )


def _job_table(root: Path) -> str:
    rows = []
    for job in list_jobs(root):
        rows.append(
            "<tr>"
            f"<td><a href='/job?id={urllib.parse.quote(job.job_id)}'>{html.escape(job.job_id)}</a></td>"
            f"<td>{html.escape(job.status)}</td>"
            f"<td>{html.escape(job.name)}</td>"
            f"<td>{html.escape(job.mode)}</td>"
            f"<td>{html.escape(job.created_at)}</td>"
            f"<td>{html.escape(job.finished_at or '')}</td>"
            f"<td><span class='pill'>{job.attempt_count}</span></td>"
            "</tr>"
        )
    if not rows:
        rows.append("<tr><td colspan='6'>No jobs yet.</td></tr>")
    return "\n".join(
        [
            "<table>",
            "<thead><tr><th>Job</th><th>Status</th><th>Name</th><th>Mode</th><th>Created</th><th>Finished</th><th>Attempts</th></tr></thead>",
            "<tbody>",
            *rows,
            "</tbody></table>",
        ]
    )


def _dashboard_body(root: Path, message: str | None = None) -> str:
    configs = _config_options(root)
    python_bins = _candidate_python_bins(root)
    default_config = "configs/tiny_scan.toml" if "configs/tiny_scan.toml" in configs else (configs[0] if configs else "")
    default_python = python_bins[0]
    banner = (
        f"<p class='meta'>{html.escape(message)}</p>"
        if message
        else "<p class='meta'>Use the big buttons below. Most jobs should stay in <strong>strict</strong> mode. If another AI gives you a terminal command, paste it into Advanced.</p>"
    )
    return _page(
        "GCT Control Panel",
        "\n".join(
            [
                "<h1>GCT Control Panel</h1>",
                banner,
                "<div class='row'>"
                "<form method='post' action='/action/run-next'><button>Run Next Queued Job</button></form>"
                "<a class='button secondary' href='/share'>Copyable Report</a>"
                "<a class='button secondary' href='/'>Refresh</a>"
                "</div>",
                "<div class='grid'>",
                "<div class='card'>"
                "<h2>Recommended Actions</h2>"
                "<p class='muted'>These use the recommended Python and strict mode automatically.</p>"
                "<form method='post' action='/action/submit-scan'>"
                f"<input type='hidden' name='config' value='{html.escape(default_config)}'>"
                f"<input type='hidden' name='mode' value='strict'>"
                f"<input type='hidden' name='python_bin' value='{html.escape(default_python)}'>"
                "<input type='hidden' name='top_k' value='15'>"
                "<button style='margin-top:6px;width:100%;'>Run Normal Test</button>"
                "<p class='muted'>A standard baseline run.</p>"
                "</form>"
                "<form method='post' action='/action/submit-pocket-map' style='margin-top:12px;'>"
                f"<input type='hidden' name='mode' value='strict'>"
                f"<input type='hidden' name='python_bin' value='{html.escape(default_python)}'>"
                "<button style='margin-top:6px;width:100%;'>Run Pocket Test</button>"
                "<p class='muted'>Checks where the current pocket of good results is.</p>"
                "</form>"
                "<form method='post' action='/action/submit-ratio-anchor' style='margin-top:12px;'>"
                f"<input type='hidden' name='mode' value='strict'>"
                f"<input type='hidden' name='python_bin' value='{html.escape(default_python)}'>"
                "<button style='margin-top:6px;width:100%;'>Run Ratio Test</button>"
                "<p class='muted'>Runs the focused `(6,4)` ratio check.</p>"
                "</form>"
                "</div>",
                "<div class='card'>"
                "<h2>What To Click</h2>"
                "<ol style='margin:0;padding-left:18px;line-height:1.7;'>"
                "<li>Click one test button.</li>"
                "<li>Click <strong>Run Next Queued Job</strong>.</li>"
                "<li>Click a job in the table to see logs and results.</li>"
                "<li>Click <strong>Copyable Report</strong> when you want text for another AI.</li>"
                "</ol>"
                "<p class='muted' style='margin-top:12px;'>Recommended Python: <code>" + html.escape(default_python) + "</code></p>"
                "</div>",
                "<div class='card'>"
                "<details>"
                "<summary style='cursor:pointer;font-weight:700;'>Advanced</summary>"
                "<p class='muted'>Only use this if another AI gives you a specific command to paste.</p>"
                "<form method='post' action='/action/submit-custom'>"
                "<label>Name</label><input name='name' value='custom-job'>"
                "<label>Mode</label><select name='mode'><option value='strict'>strict</option><option value='exploratory'>exploratory</option></select>"
                "<label>Working Directory</label><input name='cwd' value='" + html.escape(str(root)) + "'>"
                "<label>Command</label><textarea name='command'></textarea>"
                "<button style='margin-top:10px;'>Queue Custom Job</button>"
                "</form>"
                "</details>"
                "</div>",
                "</div>",
                "<div class='card' style='margin-top:16px;'>"
                "<h2>Jobs</h2>"
                f"{_job_table(root)}"
                "</div>",
            ]
        ),
    )


def _job_detail_body(root: Path, job_id: str) -> str:
    jobs = {job.job_id: job for job in list_jobs(root)}
    job = jobs[job_id]
    manifest_text = _read_text(Path(job.manifest_path))
    log_text = _read_text(Path(job.active_log_path)) if job.active_log_path else "No log yet."
    result_text = _read_text(Path(job.active_result_path)) if job.active_result_path else "No result yet."
    return _page(
        f"Job {job_id}",
        "\n".join(
            [
                f"<h1>{html.escape(job_id)}</h1>",
                "<div class='row'>"
                "<a class='button secondary' href='/'>Back</a>"
                f"<a class='button secondary' href='/job-share?id={urllib.parse.quote(job_id)}'>Copy Best Summary For AI</a>"
                f"<form method='post' action='/action/run-job'><input type='hidden' name='job_id' value='{html.escape(job_id)}'><button>Run In Background</button></form>"
                f"<form method='post' action='/action/resume-job'><input type='hidden' name='job_id' value='{html.escape(job_id)}'><button class='secondary'>Requeue</button></form>"
                "</div>",
                f"<p class='meta'>Status: <strong>{html.escape(job.status)}</strong> | Kind: {html.escape(job.kind)} | Mode: {html.escape(job.mode)}</p>",
                "<div class='grid'>",
                "<div class='card'><h2>Manifest</h2><pre>" + html.escape(manifest_text) + "</pre></div>",
                "<div class='card'><h2>Latest Result</h2><pre>" + html.escape(result_text) + "</pre></div>",
                "</div>",
                "<div class='card' style='margin-top:16px;'><h2>Latest Log</h2><pre>" + html.escape(log_text) + "</pre></div>",
            ]
        ),
    )


def _job_share_body(root: Path, job_id: str) -> str:
    jobs = {job.job_id: job for job in list_jobs(root)}
    job = jobs[job_id]
    result_text = _read_text(Path(job.active_result_path)) if job.active_result_path else "No result yet."
    log_text = _read_text(Path(job.active_log_path)) if job.active_log_path else "No log yet."
    payload = "\n".join(
        [
            f"Job ID: {job.job_id}",
            f"Status: {job.status}",
            f"Kind: {job.kind}",
            f"Mode: {job.mode}",
            f"Name: {job.name}",
            "",
            "Latest Result:",
            result_text,
            "",
            "Important Log Output:",
            _truncate_log_for_ai(log_text),
        ]
    )
    return _page(
        f"Share {job_id}",
        "\n".join(
            [
                "<h1>Copy Best Summary For AI</h1>",
                f"<div class='row'><a class='button secondary' href='/job?id={urllib.parse.quote(job_id)}'>Back To Job</a></div>",
                "<p class='meta'>Copy everything in the box below into GPT or Claude.</p>",
                "<div class='card'><textarea readonly>" + html.escape(payload) + "</textarea></div>",
            ]
        ),
    )


def _share_body(root: Path) -> str:
    text = _shareable_report(root)
    return _page(
        "Shareable Report",
        "\n".join(
            [
                "<h1>Shareable Report</h1>",
                "<div class='row'><a class='button secondary' href='/'>Back</a></div>",
                "<p class='meta'>Copy everything in the box below into another AI if you want a clean handoff.</p>",
                "<div class='card'><textarea readonly>" + html.escape(text) + "</textarea></div>",
            ]
        ),
    )


class ControlPanelHandler(BaseHTTPRequestHandler):
    root: Path

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def _send_html(self, html_text: str) -> None:
        encoded = html_text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/":
            self._send_html(_dashboard_body(self.root, message=params.get("message", [None])[0]))
            return
        if parsed.path == "/job":
            job_id = params.get("id", [""])[0]
            self._send_html(_job_detail_body(self.root, job_id))
            return
        if parsed.path == "/share":
            self._send_html(_share_body(self.root))
            return
        if parsed.path == "/job-share":
            job_id = params.get("id", [""])[0]
            self._send_html(_job_share_body(self.root, job_id))
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        form = urllib.parse.parse_qs(raw)

        def _value(name: str, default: str = "") -> str:
            return form.get(name, [default])[0]

        try:
            if parsed.path == "/action/run-next":
                _background_run_next(self.root)
                self._redirect("/?message=" + urllib.parse.quote("Started next queued job in background."))
                return
            if parsed.path == "/action/run-job":
                job_id = _value("job_id")
                _background_run(self.root, job_id)
                self._redirect("/job?id=" + urllib.parse.quote(job_id))
                return
            if parsed.path == "/action/resume-job":
                job_id = _value("job_id")
                requeue_job(self.root, job_id)
                self._redirect("/job?id=" + urllib.parse.quote(job_id))
                return
            if parsed.path == "/action/submit-scan":
                command, metadata, name = build_scan_command(
                    python_bin=_value("python_bin"),
                    config_path=(self.root / _value("config")).resolve(),
                    top_k=int(_value("top_k", "15")),
                )
                submit_job(
                    root=self.root,
                    kind="scan",
                    mode=_value("mode", "strict"),
                    name=name,
                    command=command,
                    metadata=metadata,
                    cwd=self.root,
                )
                self._redirect("/")
                return
            if parsed.path == "/action/submit-pocket-map":
                command, metadata, name = build_pocket_map_command(
                    python_bin=_value("python_bin"),
                )
                submit_job(
                    root=self.root,
                    kind="pocket_map",
                    mode=_value("mode", "strict"),
                    name=name,
                    command=command,
                    metadata=metadata,
                    cwd=self.root,
                )
                self._redirect("/")
                return
            if parsed.path == "/action/submit-ratio-anchor":
                command, metadata, name = build_ratio_anchor_command(
                    python_bin=_value("python_bin"),
                )
                submit_job(
                    root=self.root,
                    kind="ratio_anchor_study",
                    mode=_value("mode", "strict"),
                    name=name,
                    command=command,
                    metadata=metadata,
                    cwd=self.root,
                )
                self._redirect("/")
                return
            if parsed.path == "/action/submit-custom":
                command_text = _value("command").strip()
                command = shlex.split(command_text)
                if not command:
                    self._redirect("/")
                    return
                submit_job(
                    root=self.root,
                    kind="custom",
                    mode=_value("mode", "strict"),
                    name=_value("name", "custom-job"),
                    command=command,
                    metadata={"source": "control_panel_custom", "command_text": command_text},
                    cwd=Path(_value("cwd", str(self.root))),
                )
                self._redirect("/")
                return
        except Exception as exc:  # noqa: BLE001
            self._send_html(_dashboard_body(self.root, message=f"Error: {exc}"))
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return


def serve_control_panel(root: Path, *, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    handler = type("GCTControlPanelHandler", (ControlPanelHandler,), {"root": root.resolve()})
    server = ThreadingHTTPServer((host, port), handler)
    if open_browser:
        webbrowser.open(f"http://{host}:{port}/")
    try:
        server.serve_forever()
    finally:
        server.server_close()
