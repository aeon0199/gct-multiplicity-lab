from __future__ import annotations

from pathlib import Path

import typer

from .adversarial_closure_arena import run_adversarial_closure_arena
from .backends.sage_stub import resolve_sage_bin, sage_available
from .candidate_generator import generate_candidates, iter_search_slices
from .config_loader import load_scan_config
from .det_side_filter import build_det_backend
from .perm_side_probe import build_perm_backend
from .rank_candidates import summarize_evaluations
from .reporting import (
    build_arena_calibration_table,
    build_arena_event_table,
    build_arena_probe_table,
    build_arena_profile_table,
    build_benchmark_table,
    build_closure_subtest_table,
    build_hwv_table,
    build_rank_table,
    save_gap_plot,
    write_arena_markdown_report,
    write_markdown_report,
)
from .storage import ResultStore
from .stretch_ray_runner import evaluate_stretch_ray

app = typer.Typer(add_completion=False, help="Run multiplicity-gap scans for GCT.")


def _parse_stretch_factors(value: str) -> tuple[int, ...]:
    factors = tuple(sorted({int(part.strip()) for part in value.split(",") if part.strip()}))
    if not factors:
        raise typer.BadParameter("At least one stretch factor is required.")
    if 1 not in factors or 2 not in factors:
        raise typer.BadParameter("Arena stretch factors must include both k=1 and k=2 for the stretch gate.")
    return factors


@app.command()
def describe_config(config: Path = Path("configs/tiny_scan.toml")) -> None:
    """Print the active scan config."""

    scan_config = load_scan_config(config.resolve())
    typer.echo(scan_config)


@app.command()
def backend_status() -> None:
    """Show whether the exact Sage backend is currently available."""

    typer.echo(
        {
            "sage_available": sage_available(),
            "sage_bin": None if resolve_sage_bin() is None else str(resolve_sage_bin()),
            "structural_proxy_backend": "ready",
            "sage_exact_backend": "ready" if sage_available() else "not available",
        }
    )


@app.command()
def scan(
    config: Path = Path("configs/tiny_scan.toml"),
    top_k: int = 15,
) -> None:
    """Run a search and store the result in DuckDB."""

    config_path = config.resolve()
    scan_config = load_scan_config(config_path)
    det_backend = build_det_backend(scan_config.det_backend)
    perm_backend = build_perm_backend(scan_config.perm_backend)
    store = ResultStore(scan_config.database_path)

    try:
        run_id = store.start_run(scan_config)
        total_candidates = 0
        for search_slice in iter_search_slices(scan_config):
            candidates = generate_candidates(search_slice, scan_config)
            for candidate in candidates:
                total_candidates += 1
                store.store_candidate(run_id, candidate)
                evaluations = evaluate_stretch_ray(
                    candidate=candidate,
                    stretch_factors=scan_config.stretch_factors,
                    det_backend=det_backend,
                    perm_backend=perm_backend,
                    row_budget=scan_config.max_rows,
                )
                for evaluation in evaluations:
                    store.store_evaluation(run_id, evaluation)
                ranking = summarize_evaluations(candidate.candidate_id, evaluations)
                store.store_ranking(run_id, ranking)

        frame = build_rank_table(store, run_id=run_id, limit=top_k)
        benchmark_frame = build_benchmark_table(store, run_id=run_id)
        hwv_frame = build_hwv_table(store, run_id=run_id, limit=top_k)
        closure_subtest_frame = build_closure_subtest_table(store, run_id=run_id, limit=top_k)
        write_markdown_report(
            frame,
            benchmark_frame,
            hwv_frame,
            closure_subtest_frame,
            scan_config.markdown_report_path,
            run_id=run_id,
        )
        save_gap_plot(frame, scan_config.plot_path)
        typer.echo(
            {
                "run_id": run_id,
                "candidates_scanned": total_candidates,
                "database": str(scan_config.database_path),
                "report": str(scan_config.markdown_report_path),
                "plot": str(scan_config.plot_path),
            }
        )
        typer.echo(frame.to_string(index=False))
        if not benchmark_frame.empty:
            typer.echo("")
            typer.echo("Generator Benchmark Comparison")
            typer.echo(benchmark_frame.to_string(index=False))
        if not hwv_frame.empty:
            typer.echo("")
            typer.echo("HWV / Orbit / Closure")
            typer.echo(hwv_frame.to_string(index=False))
        if not closure_subtest_frame.empty:
            typer.echo("")
            typer.echo("Closure Subtests")
            typer.echo(closure_subtest_frame.to_string(index=False))
    finally:
        store.close()


@app.command()
def report(
    config: Path = Path("configs/tiny_scan.toml"),
    run_id: str | None = None,
    limit: int = 20,
) -> None:
    """Render report assets for the latest run or a specific run."""

    scan_config = load_scan_config(config.resolve())
    store = ResultStore(scan_config.database_path)
    try:
        active_run_id = run_id or store.latest_run_id()
        if active_run_id is None:
            raise typer.BadParameter("No runs found in the DuckDB database yet.")
        frame = build_rank_table(store, run_id=active_run_id, limit=limit)
        benchmark_frame = build_benchmark_table(store, run_id=active_run_id)
        hwv_frame = build_hwv_table(store, run_id=active_run_id, limit=limit)
        closure_subtest_frame = build_closure_subtest_table(store, run_id=active_run_id, limit=limit)
        write_markdown_report(
            frame,
            benchmark_frame,
            hwv_frame,
            closure_subtest_frame,
            scan_config.markdown_report_path,
            run_id=active_run_id,
        )
        save_gap_plot(frame, scan_config.plot_path)
        typer.echo(frame.to_string(index=False))
        if not benchmark_frame.empty:
            typer.echo("")
            typer.echo("Generator Benchmark Comparison")
            typer.echo(benchmark_frame.to_string(index=False))
        if not hwv_frame.empty:
            typer.echo("")
            typer.echo("HWV / Orbit / Closure")
            typer.echo(hwv_frame.to_string(index=False))
        if not closure_subtest_frame.empty:
            typer.echo("")
            typer.echo("Closure Subtests")
            typer.echo(closure_subtest_frame.to_string(index=False))
    finally:
        store.close()


@app.command()
def hwv_report(
    config: Path = Path("configs/tiny_scan.toml"),
    run_id: str | None = None,
    limit: int = 20,
) -> None:
    """Show the highest-weight / orbit / closure table for a run."""

    scan_config = load_scan_config(config.resolve())
    store = ResultStore(scan_config.database_path)
    try:
        active_run_id = run_id or store.latest_run_id()
        if active_run_id is None:
            raise typer.BadParameter("No runs found in the DuckDB database yet.")
        hwv_frame = build_hwv_table(store, run_id=active_run_id, limit=limit)
        typer.echo(hwv_frame.to_string(index=False) if not hwv_frame.empty else "No HWV data found.")
    finally:
        store.close()


@app.command()
def closure_report(
    config: Path = Path("configs/tiny_scan.toml"),
    run_id: str | None = None,
    limit: int = 20,
) -> None:
    """Show the stored closure subtests for a run."""

    scan_config = load_scan_config(config.resolve())
    store = ResultStore(scan_config.database_path)
    try:
        active_run_id = run_id or store.latest_run_id()
        if active_run_id is None:
            raise typer.BadParameter("No runs found in the DuckDB database yet.")
        frame = build_closure_subtest_table(store, run_id=active_run_id, limit=limit)
        typer.echo(frame.to_string(index=False) if not frame.empty else "No closure subtests found.")
    finally:
        store.close()


@app.command()
def arena(
    config: Path = Path("configs/tiny_scan.toml"),
    run_id: str | None = None,
    top_families: int = 3,
    stretch_factors: str = "1,2,3",
    limit: int = 20,
) -> None:
    """Run the adversarial closure arena on the top surviving families."""

    scan_config = load_scan_config(config.resolve())
    factors = _parse_stretch_factors(stretch_factors)
    det_backend = build_det_backend(scan_config.det_backend)
    perm_backend = build_perm_backend(scan_config.perm_backend)
    store = ResultStore(scan_config.database_path)
    try:
        source_run_id = run_id or store.latest_run_id()
        if source_run_id is None:
            raise typer.BadParameter("No source scan run found in the DuckDB database yet.")
        top_frame = store.top_candidates(source_run_id, limit=top_families)
        if top_frame.empty:
            raise typer.BadParameter("No ranked candidates available for the requested source run.")
        candidate_ids = list(top_frame["candidate_id"].head(top_families))
        candidates = [store.load_candidate(source_run_id, candidate_id) for candidate_id in candidate_ids]
        arena_artifacts = run_adversarial_closure_arena(
            candidates=candidates,
            stretch_factors=factors,
            det_backend=det_backend,
            perm_backend=perm_backend,
        )
        arena_run_id = store.start_arena_run(
            source_run_id=source_run_id,
            scan_name=scan_config.scan_name,
            top_family_count=top_families,
            stretch_factors=factors,
            manifest=arena_artifacts.manifest,
        )
        store.store_arena_probe_results(arena_run_id, list(arena_artifacts.probe_results))
        store.store_arena_profiles(arena_run_id, list(arena_artifacts.profiles))
        store.store_arena_events(arena_run_id, list(arena_artifacts.events))
        store.store_probe_calibration(arena_run_id, list(arena_artifacts.calibrations))
        profile_frame = build_arena_profile_table(store, arena_run_id=arena_run_id, limit=limit)
        probe_frame = build_arena_probe_table(store, arena_run_id=arena_run_id, limit=max(limit * 4, limit))
        event_frame = build_arena_event_table(store, arena_run_id=arena_run_id, limit=max(limit * 6, limit))
        calibration_frame = build_arena_calibration_table(store, arena_run_id=arena_run_id)
        arena_report_path = scan_config.markdown_report_path.with_name("arena_report.md")
        write_arena_markdown_report(
            profile_frame=profile_frame,
            probe_frame=probe_frame,
            event_frame=event_frame,
            calibration_frame=calibration_frame,
            path=arena_report_path,
            arena_run_id=arena_run_id,
        )
        typer.echo(
            {
                "arena_run_id": arena_run_id,
                "source_run_id": source_run_id,
                "families_attacked": len(candidates),
                "controls_generated": sum(1 for profile in arena_artifacts.profiles if profile.candidate_role == "control"),
                "database": str(scan_config.database_path),
                "report": str(arena_report_path),
            }
        )
        typer.echo(profile_frame.to_string(index=False))
        if not calibration_frame.empty:
            typer.echo("")
            typer.echo("Probe Calibration")
            typer.echo(calibration_frame.to_string(index=False))
        if not probe_frame.empty:
            typer.echo("")
            typer.echo("Arena Probe Results")
            typer.echo(probe_frame.to_string(index=False))
        if not event_frame.empty:
            typer.echo("")
            typer.echo("Arena Events")
            typer.echo(event_frame.head(limit).to_string(index=False))
    finally:
        store.close()


@app.command()
def arena_report(
    config: Path = Path("configs/tiny_scan.toml"),
    arena_run_id: str | None = None,
    limit: int = 20,
) -> None:
    """Show the latest stored arena profiles and probe results."""

    scan_config = load_scan_config(config.resolve())
    store = ResultStore(scan_config.database_path)
    try:
        active_arena_run_id = arena_run_id or store.latest_arena_run_id()
        if active_arena_run_id is None:
            raise typer.BadParameter("No arena runs found in the DuckDB database yet.")
        profile_frame = build_arena_profile_table(store, arena_run_id=active_arena_run_id, limit=limit)
        probe_frame = build_arena_probe_table(store, arena_run_id=active_arena_run_id, limit=max(limit * 4, limit))
        event_frame = build_arena_event_table(store, arena_run_id=active_arena_run_id, limit=max(limit * 6, limit))
        calibration_frame = build_arena_calibration_table(store, arena_run_id=active_arena_run_id)
        typer.echo(profile_frame.to_string(index=False) if not profile_frame.empty else "No arena profiles found.")
        if not calibration_frame.empty:
            typer.echo("")
            typer.echo("Probe Calibration")
            typer.echo(calibration_frame.to_string(index=False))
        if not probe_frame.empty:
            typer.echo("")
            typer.echo("Arena Probe Results")
            typer.echo(probe_frame.to_string(index=False))
        if not event_frame.empty:
            typer.echo("")
            typer.echo("Arena Events")
            typer.echo(event_frame.to_string(index=False))
    finally:
        store.close()


if __name__ == "__main__":
    app()
