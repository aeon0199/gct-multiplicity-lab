from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from importlib.util import find_spec

from ..experiment_io import hash_payload, save_json_atomic
from ..models import Candidate, DeterminantSignal, PermanentSignal
from .base import DeterminantBackend, PermanentBackend

DEFAULT_SAGE_CANDIDATES = (
    os.environ.get("GCT_SAGE_BIN"),
    os.environ.get("SAGE_BIN"),
    str(Path(sys.executable).resolve().parent / "sage"),
    shutil.which("sage"),
)


def _current_process_has_sage() -> bool:
    return find_spec("sage") is not None or find_spec("sageall") is not None


def resolve_sage_bin() -> Path | None:
    for candidate in DEFAULT_SAGE_CANDIDATES:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return None


def sage_available() -> bool:
    return _current_process_has_sage() or resolve_sage_bin() is not None


def _candidate_payload(candidate: Candidate) -> dict[str, Any]:
    return {
        "partition": list(candidate.partition),
        "base_partition": list(candidate.base_partition or candidate.partition),
        "n": candidate.search_slice.n,
        "N": candidate.search_slice.N,
        "degree": candidate.search_slice.degree,
        "family": candidate.family,
        "stretch_factor": candidate.stretch_factor,
        "witness_mode": candidate.witness_mode,
    }


def _prepare_sage_environment() -> tuple[Path, dict[str, str]]:
    sage_bin = resolve_sage_bin()
    if sage_bin is None:
        raise RuntimeError(
            "No Sage executable found. Install SageMath or set GCT_SAGE_BIN to a valid `sage` binary."
        )

    env = os.environ.copy()
    sage_bin_dir = str(sage_bin.parent)
    current_path = env.get("PATH", "")
    if sage_bin_dir not in current_path.split(os.pathsep):
        env["PATH"] = sage_bin_dir if not current_path else sage_bin_dir + os.pathsep + current_path
    env.setdefault("SAGE_LOCAL", str(sage_bin.parent.parent))
    os.environ.update({"PATH": env["PATH"], "SAGE_LOCAL": env["SAGE_LOCAL"]})
    return sage_bin, env


def _exact_cache_root() -> Path:
    return Path.cwd() / "data" / "exact_cache"


def _cache_path(mode: str, candidate: Candidate) -> Path:
    cache_key = hash_payload(
        {
            "mode": mode,
            "payload": _candidate_payload(candidate),
            "cache_version": 1,
        }
    )
    return _exact_cache_root() / mode / f"{cache_key}.json"


def _load_cached_signal(mode: str, candidate: Candidate) -> dict[str, Any] | None:
    path = _cache_path(mode, candidate)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or "result" not in payload:
        return None
    result = payload["result"]
    return result if isinstance(result, dict) else None


def _save_cached_signal(mode: str, candidate: Candidate, result: dict[str, Any]) -> None:
    path = _cache_path(mode, candidate)
    payload = {
        "mode": mode,
        "candidate": _candidate_payload(candidate),
        "result": result,
    }
    save_json_atomic(path, payload)


def _run_external_sage(mode: str, candidate: Candidate) -> dict[str, Any]:
    sage_bin, env = _prepare_sage_environment()
    payload = json.dumps(_candidate_payload(candidate), sort_keys=True)
    command = [
        str(sage_bin),
        "-python",
        "-m",
        "gct_multiplicity_lab.backends.sage_runner",
        mode,
    ]
    completed = subprocess.run(
        command,
        input=payload,
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "External Sage backend failed.\n"
            f"Command: {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )

    for line in reversed(completed.stdout.splitlines()):
        if line.strip():
            return json.loads(line)
    raise RuntimeError("External Sage backend returned no JSON payload.")


def _compute_signal(mode: str, candidate: Candidate) -> dict[str, Any]:
    cached = _load_cached_signal(mode, candidate)
    if cached is not None:
        return cached
    _prepare_sage_environment()
    if _current_process_has_sage():
        from .sage_runtime import compute_determinant_signal, compute_permanent_signal

        if mode == "determinant":
            result = compute_determinant_signal(_candidate_payload(candidate))
            _save_cached_signal(mode, candidate, result)
            return result
        if mode == "permanent":
            result = compute_permanent_signal(_candidate_payload(candidate))
            _save_cached_signal(mode, candidate, result)
            return result
        raise ValueError(f"Unknown Sage mode: {mode}")

    result = _run_external_sage(mode, candidate)
    _save_cached_signal(mode, candidate, result)
    return result


class SageDeterminantBackend(DeterminantBackend):
    name = "sage-exact"
    exact = True

    def evaluate(self, candidate: Candidate) -> DeterminantSignal:
        payload = _compute_signal("determinant", candidate)
        return DeterminantSignal(
            backend=self.name,
            exact=True,
            suppression_score=float(payload["suppression_score"]),
            details=dict(payload["details"]),
        )


class SagePermanentBackend(PermanentBackend):
    name = "sage-exact"
    exact = True

    def evaluate(self, candidate: Candidate) -> PermanentSignal:
        payload = _compute_signal("permanent", candidate)
        return PermanentSignal(
            backend=self.name,
            exact=True,
            positivity_score=float(payload["positivity_score"]),
            details=dict(payload["details"]),
        )
