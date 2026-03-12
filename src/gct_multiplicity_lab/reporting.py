from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .storage import ResultStore
from .witness_modes import witness_spec


def build_rank_table(store: ResultStore, run_id: str, limit: int = 20) -> pd.DataFrame:
    return store.top_candidates(run_id=run_id, limit=limit)


def build_benchmark_table(store: ResultStore, run_id: str) -> pd.DataFrame:
    return store.benchmark_comparison_table(run_id=run_id)


def build_hwv_table(store: ResultStore, run_id: str, limit: int = 20) -> pd.DataFrame:
    return store.top_hwv_evaluations(run_id=run_id, limit=limit)


def build_closure_subtest_table(store: ResultStore, run_id: str, limit: int = 20) -> pd.DataFrame:
    return store.top_closure_subtests(run_id=run_id, limit=limit)


def build_arena_profile_table(store: ResultStore, arena_run_id: str, limit: int = 20) -> pd.DataFrame:
    frame = store.top_arena_profiles(arena_run_id=arena_run_id, limit=limit)
    return frame.where(pd.notnull(frame), None)


def build_arena_probe_table(store: ResultStore, arena_run_id: str, limit: int = 50) -> pd.DataFrame:
    return store.arena_probe_table(arena_run_id=arena_run_id, limit=limit)


def build_arena_event_table(store: ResultStore, arena_run_id: str, limit: int = 80) -> pd.DataFrame:
    return store.arena_event_table(arena_run_id=arena_run_id, limit=limit)


def build_arena_calibration_table(store: ResultStore, arena_run_id: str) -> pd.DataFrame:
    return store.arena_calibration_table(arena_run_id=arena_run_id)


def write_markdown_report(
    frame: pd.DataFrame,
    benchmark_frame: pd.DataFrame,
    hwv_frame: pd.DataFrame,
    closure_subtest_frame: pd.DataFrame,
    path: Path,
    run_id: str,
    witness_mode: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = "_No candidates were ranked in this run._" if frame.empty else frame.to_markdown(index=False)
    hwv_table = (
        "_No HWV / orbit / closure records were captured in this run._"
        if hwv_frame.empty
        else hwv_frame.to_markdown(index=False)
    )
    benchmark_table = (
        "_No benchmark comparison records were captured in this run._"
        if benchmark_frame.empty
        else benchmark_frame.to_markdown(index=False)
    )
    closure_subtest_table = (
        "_No closure subtests were recorded in this run._"
        if closure_subtest_frame.empty
        else closure_subtest_frame.to_markdown(index=False)
    )
    witness = witness_spec(witness_mode)
    lines = [
        f"# GCT Multiplicity Lab Report",
        "",
        f"- Run ID: `{run_id}`",
        f"- Candidates shown: `{len(frame)}`",
        f"- Witness mode: `{witness.name}`",
        f"- Witness summary: {witness.summary}",
        f"- Stretch semantics: {witness.stretch_semantics}",
        f"- Gap semantics: {witness.gap_semantics}",
        "",
        "## Ranked Candidates",
        "",
        table,
        "",
        "## Generator Benchmark Comparison",
        "",
        benchmark_table,
        "",
        "## HWV / Orbit / Closure",
        "",
        hwv_table,
        "",
        "## Closure Subtests",
        "",
        closure_subtest_table,
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_arena_markdown_report(
    profile_frame: pd.DataFrame,
    probe_frame: pd.DataFrame,
    event_frame: pd.DataFrame,
    calibration_frame: pd.DataFrame,
    path: Path,
    arena_run_id: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile_table = (
        "_No arena profiles were produced in this run._"
        if profile_frame.empty
        else profile_frame.to_markdown(index=False)
    )
    probe_table = (
        "_No arena probe results were produced in this run._"
        if probe_frame.empty
        else probe_frame.to_markdown(index=False)
    )
    event_table = (
        "_No arena events were captured in this run._"
        if event_frame.empty
        else event_frame.to_markdown(index=False)
    )
    calibration_table = (
        "_No probe calibration records were produced in this run._"
        if calibration_frame.empty
        else calibration_frame.to_markdown(index=False)
    )
    lines = [
        "# GCT Adversarial Closure Arena Report",
        "",
        f"- Arena Run ID: `{arena_run_id}`",
        f"- Families shown: `{len(profile_frame)}`",
        "",
        "## Family Profiles",
        "",
        profile_table,
        "",
        "## Probe Results",
        "",
        probe_table,
        "",
        "## Probe Calibration",
        "",
        calibration_table,
        "",
        "## Event Log Preview",
        "",
        event_table,
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def save_gap_plot(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if frame.empty:
        return
    plt.figure(figsize=(10, 6))
    plt.bar(frame["candidate_id"], frame["rank_score"], color="#355070")
    plt.xticks(rotation=75, ha="right")
    plt.ylabel("Rank score")
    plt.xlabel("Candidate")
    plt.title("Top multiplicity-gap candidates")
    plt.tight_layout()
    plt.savefig(path, dpi=180)
    plt.close()
