from __future__ import annotations

from pathlib import Path
import webbrowser

import typer

from .adversarial_closure_arena import run_adversarial_closure_arena
from .backends.sage_stub import resolve_sage_bin, sage_available
from .candidate_generator import generate_candidates, iter_search_slices
from .config_loader import load_scan_config
from .control_panel import serve_control_panel
from .det_side_filter import build_det_backend
from .fiber_sweep import run_fiber_sweep
from .perm_side_probe import build_perm_backend
from .pocket_map import run_two_row_pocket_map, scoped_pocket_slices
from .prediction_study import run_prediction_study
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
from .ratio_anchor_study import run_ratio_anchor_study
from .runner import (
    build_arena_command,
    build_fiber_sweep_command,
    build_pocket_map_command,
    build_prediction_study_command,
    build_ratio_anchor_command,
    build_scan_command,
    build_scoped_pocket_map_command,
    default_python_bin,
    execute_job,
    execute_job_live,
    execute_next_job,
    list_jobs,
    render_dashboard,
    requeue_job,
    submit_job,
)
from .storage import ResultStore
from .stretch_ray_runner import evaluate_stretch_ray
from .trimmed_partition_diagnostic import run_trimmed_partition_diagnostic
from .witness_modes import list_witness_modes, witness_spec

app = typer.Typer(add_completion=False, help="Run multiplicity-gap scans for GCT.")
runner_app = typer.Typer(add_completion=False, help="Strict experiment runner and queue.")
app.add_typer(runner_app, name="runner")


def _parse_stretch_factors(value: str) -> tuple[int, ...]:
    factors = tuple(sorted({int(part.strip()) for part in value.split(",") if part.strip()}))
    if not factors:
        raise typer.BadParameter("At least one stretch factor is required.")
    if 1 not in factors or 2 not in factors:
        raise typer.BadParameter("Arena stretch factors must include both k=1 and k=2 for the stretch gate.")
    return factors


def _parse_degree_values(value: str | None) -> tuple[int, ...] | None:
    if value is None:
        return None
    values = tuple(sorted({int(part.strip()) for part in value.split(",") if part.strip()}))
    if not values:
        raise typer.BadParameter("At least one degree value is required.")
    return values


def _parse_int_tuple(value: str) -> tuple[int, ...]:
    values = tuple(int(part.strip()) for part in value.split(",") if part.strip())
    if not values:
        raise typer.BadParameter("At least one value is required.")
    return values


@app.command()
def describe_config(config: Path = Path("configs/tiny_scan.toml")) -> None:
    """Print the active scan config."""

    scan_config = load_scan_config(config.resolve())
    typer.echo(
        {
            "config": scan_config,
            "witness": witness_spec(scan_config.witness_mode),
        }
    )


@app.command()
def backend_status() -> None:
    """Show whether the exact Sage backend is currently available."""

    typer.echo(
        {
            "sage_available": sage_available(),
            "sage_bin": None if resolve_sage_bin() is None else str(resolve_sage_bin()),
            "structural_proxy_backend": "ready",
            "sage_exact_backend": "ready" if sage_available() else "not available",
            "witness_modes": list(list_witness_modes()),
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
            witness_mode=scan_config.witness_mode,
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
            witness_mode=scan_config.witness_mode,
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


@app.command("ratio-anchor-study")
def ratio_anchor_study(
    det_backend: str = "sage-exact",
    perm_backend: str = "sage-exact",
) -> None:
    """Run the focused ratio-growth anchor study around the (6,4) family."""

    root = Path.cwd()
    results = run_ratio_anchor_study(
        root=root,
        det_backend_name=det_backend,
        perm_backend_name=perm_backend,
    )
    typer.echo(
        {
            "run_id": results["run_id"],
            "study_hash": results["study_hash"],
            "report": results["report"],
            "json": results["json"],
        }
    )
    for row in results["summary"]:
        typer.echo(row)
    typer.echo("")
    typer.echo("Bucket Comparison")
    for row in results["bucket_comparison"]:
        typer.echo(row)


@app.command("pocket-map")
def pocket_map(
    det_backend: str = "sage-exact",
    perm_backend: str = "sage-exact",
    n_size: int | None = None,
    ambient_n: int | None = None,
    degrees: str | None = None,
    workers: int | None = None,
) -> None:
    """Map two-row ratio-growth pockets across fixed regimes."""

    root = Path.cwd()
    degree_values = _parse_degree_values(degrees)
    results = run_two_row_pocket_map(
        root=root,
        det_backend_name=det_backend,
        perm_backend_name=perm_backend,
        slice_specs=scoped_pocket_slices(n=n_size, N=ambient_n, degrees=degree_values),
        max_workers=workers,
        progress_callback=typer.echo,
    )
    typer.echo(
        {
            "run_id": results["run_id"],
            "study_hash": results["study_hash"],
            "report": results["report"],
            "json": results["json"],
        }
    )
    typer.echo("")
    typer.echo("Regime Comparison")
    for row in results["regime_comparison"]:
        typer.echo(row)
    typer.echo("")
    typer.echo("Partition Summary")
    for row in results["summary"]:
        typer.echo(row)


@app.command("prediction-study")
def prediction_study(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    det_backend: str = "sage-exact",
    perm_backend: str = "sage-exact",
    workers: int | None = None,
) -> None:
    """Run the hook/near-hook prediction study for a single regime."""

    root = Path.cwd()
    results = run_prediction_study(
        root=root,
        n=n_size,
        N=ambient_n,
        degree=degree,
        det_backend_name=det_backend,
        perm_backend_name=perm_backend,
        max_workers=workers,
        progress_callback=typer.echo,
    )
    typer.echo(
        {
            "run_id": results["run_id"],
            "study_hash": results["study_hash"],
            "report": results["report"],
            "json": results["json"],
        }
    )
    typer.echo("")
    typer.echo("Targets")
    for row in results["targets"]:
        typer.echo(row)
    typer.echo("")
    typer.echo("Prediction Results")
    for row in results["rows"]:
        typer.echo(row)


@app.command("fiber-sweep")
def fiber_sweep(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    det_backend: str = "sage-exact",
    perm_backend: str = "sage-exact",
    k_values: str = "1,2",
    survivor_k_values: str = "3,4,5",
) -> None:
    """Run the full lift-fiber sweep for the hook core in a single regime."""

    root = Path.cwd()
    results = run_fiber_sweep(
        root=root,
        n=n_size,
        N=ambient_n,
        degree=degree,
        det_backend_name=det_backend,
        perm_backend_name=perm_backend,
        k_values=_parse_int_tuple(k_values),
        survivor_k_values=_parse_int_tuple(survivor_k_values),
        progress_callback=typer.echo,
    )
    typer.echo(
        {
            "run_id": results["run_id"],
            "study_hash": results["study_hash"],
            "report": results["report"],
            "json": results["json"],
        }
    )
    typer.echo("")
    typer.echo("Lift Summary")
    for row in results["lift_summaries"]:
        typer.echo(row)


@app.command("trimmed-diagnostic")
def trimmed_diagnostic() -> None:
    """Build the trimmed-partition comparison report from the latest exact artifacts."""

    results = run_trimmed_partition_diagnostic(Path.cwd())
    typer.echo(
        {
            "run_id": results["run_id"],
            "study_hash": results["study_hash"],
            "report": results["report"],
            "json": results["json"],
        }
    )
    typer.echo("")
    typer.echo("Signature Summary")
    for row in results["summary"]:
        typer.echo(row)


@runner_app.command("submit-scan")
def runner_submit_scan(
    config: Path = Path("configs/tiny_scan.toml"),
    mode: str = "strict",
    top_k: int = 15,
    python_bin: str = default_python_bin(),
) -> None:
    """Queue a scan job for the external runner."""

    root = Path.cwd()
    command, metadata, name = build_scan_command(
        python_bin=python_bin,
        config_path=config,
        top_k=top_k,
    )
    job = submit_job(
        root=root,
        kind="scan",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("submit-arena")
def runner_submit_arena(
    config: Path = Path("configs/tiny_scan.toml"),
    mode: str = "strict",
    run_id: str | None = None,
    top_families: int = 3,
    stretch_factors: str = "1,2,3",
    limit: int = 20,
    python_bin: str = default_python_bin(),
) -> None:
    """Queue an arena job for the external runner."""

    root = Path.cwd()
    command, metadata, name = build_arena_command(
        python_bin=python_bin,
        config_path=config,
        run_id=run_id,
        top_families=top_families,
        stretch_factors=stretch_factors,
        limit=limit,
    )
    job = submit_job(
        root=root,
        kind="arena",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("submit-ratio-anchor")
def runner_submit_ratio_anchor(
    mode: str = "strict",
    python_bin: str = default_python_bin(),
) -> None:
    """Queue the ratio-anchor study for the external runner."""

    root = Path.cwd()
    command, metadata, name = build_ratio_anchor_command(python_bin=python_bin)
    job = submit_job(
        root=root,
        kind="ratio_anchor_study",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("submit-pocket-map")
def runner_submit_pocket_map(
    mode: str = "strict",
    python_bin: str = default_python_bin(),
    n_size: int | None = None,
    ambient_n: int | None = None,
    degrees: str | None = None,
    workers: int | None = None,
) -> None:
    """Queue the two-row pocket map for the external runner."""

    root = Path.cwd()
    degree_values = _parse_degree_values(degrees)
    if n_size is None and ambient_n is None and degree_values is None:
        command, metadata, name = build_pocket_map_command(python_bin=python_bin)
    else:
        if n_size is None or ambient_n is None or degree_values is None:
            raise typer.BadParameter("Scoped pocket-map runs require --n-size, --ambient-n, and --degrees.")
        command, metadata, name = build_scoped_pocket_map_command(
            python_bin=python_bin,
            n=n_size,
            N=ambient_n,
            degrees=degree_values,
        )
    if workers is not None:
        command.extend(["--workers", str(workers)])
        metadata["workers"] = workers
    job = submit_job(
        root=root,
        kind="pocket_map",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("submit-prediction-study")
def runner_submit_prediction_study(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    mode: str = "strict",
    python_bin: str = default_python_bin(),
    workers: int | None = None,
) -> None:
    """Queue the prediction study for the external runner."""

    root = Path.cwd()
    command, metadata, name = build_prediction_study_command(
        python_bin=python_bin,
        n=n_size,
        N=ambient_n,
        degree=degree,
    )
    if workers is not None:
        command.extend(["--workers", str(workers)])
        metadata["workers"] = workers
    job = submit_job(
        root=root,
        kind="prediction_study",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("submit-fiber-sweep")
def runner_submit_fiber_sweep(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    k_values: str = "1,2",
    survivor_k_values: str = "3,4,5",
    mode: str = "strict",
    python_bin: str = default_python_bin(),
) -> None:
    """Queue the hook-core fiber sweep for the external runner."""

    root = Path.cwd()
    command, metadata, name = build_fiber_sweep_command(
        python_bin=python_bin,
        n=n_size,
        N=ambient_n,
        degree=degree,
        k_values=_parse_int_tuple(k_values),
        survivor_k_values=_parse_int_tuple(survivor_k_values),
    )
    job = submit_job(
        root=root,
        kind="fiber_sweep",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
        cwd=root,
    )
    typer.echo(job)


@runner_app.command("run-next")
def runner_run_next() -> None:
    """Run the next queued job."""

    job = execute_next_job(Path.cwd())
    if job is None:
        typer.echo("No queued jobs.")
        return
    typer.echo({"job_id": job.job_id, "status": job.status, "log": job.active_log_path, "result": job.active_result_path})


@runner_app.command("run")
def runner_run(job_id: str) -> None:
    """Run a specific queued job."""

    job = execute_job(Path.cwd(), job_id)
    typer.echo({"job_id": job.job_id, "status": job.status, "log": job.active_log_path, "result": job.active_result_path})


@runner_app.command("run-next-live")
def runner_run_next_live() -> None:
    """Run the next queued job with live terminal output and a clear finish summary."""

    root = Path.cwd()
    jobs = list_jobs(root)
    next_job = next((job for job in reversed(jobs) if job.status == "queued"), None)
    if next_job is None:
        typer.echo("No queued jobs.")
        return
    execute_job_live(root, next_job.job_id)


@runner_app.command("run-live")
def runner_run_live(job_id: str) -> None:
    """Run a specific queued job with live terminal output and a clear finish summary."""

    execute_job_live(Path.cwd(), job_id)


@runner_app.command("resume")
def runner_resume(job_id: str) -> None:
    """Requeue a failed or finished job."""

    typer.echo(requeue_job(Path.cwd(), job_id))


@runner_app.command("list")
def runner_list() -> None:
    """List queued, running, and finished jobs."""

    for job in list_jobs(Path.cwd()):
        typer.echo(job)


@runner_app.command("dashboard")
def runner_dashboard(
    output: Path = Path("reports/runner_dashboard.html"),
    launch: bool = True,
) -> None:
    """Render the local runner dashboard HTML."""

    path = render_dashboard(Path.cwd(), output_path=Path.cwd() / output)
    if launch:
        webbrowser.open(path.as_uri())
    typer.echo({"dashboard": str(path)})


@runner_app.command("control-panel")
def runner_control_panel(
    host: str = "127.0.0.1",
    port: int = 8765,
    no_open: bool = False,
) -> None:
    """Start the local web control panel."""

    typer.echo({"control_panel": f"http://{host}:{port}/"})
    serve_control_panel(Path.cwd(), host=host, port=port, open_browser=not no_open)


def _run_submitted_job_live(*, root: Path, job_kind: str, mode: str, name: str, command: list[str], metadata: dict[str, object]) -> None:
    job = submit_job(
        root=root,
        kind=job_kind,
        mode=mode,
        name=name,
        command=command,
        metadata=dict(metadata),
        cwd=root,
    )
    typer.echo(f"Queued job {job.job_id}.")
    execute_job_live(root, job.job_id)


@runner_app.command("start-scan")
def runner_start_scan(
    config: Path = Path("configs/tiny_scan.toml"),
    mode: str = "strict",
    top_k: int = 15,
    python_bin: str = default_python_bin(),
) -> None:
    """Queue a scan job and run it immediately with live terminal output."""

    root = Path.cwd()
    command, metadata, name = build_scan_command(
        python_bin=python_bin,
        config_path=config,
        top_k=top_k,
    )
    _run_submitted_job_live(
        root=root,
        job_kind="scan",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
    )


@runner_app.command("start-ratio-anchor")
def runner_start_ratio_anchor(
    mode: str = "strict",
    python_bin: str = default_python_bin(),
) -> None:
    """Queue the ratio-anchor study and run it immediately with live terminal output."""

    root = Path.cwd()
    command, metadata, name = build_ratio_anchor_command(python_bin=python_bin)
    _run_submitted_job_live(
        root=root,
        job_kind="ratio_anchor_study",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
    )


@runner_app.command("start-pocket-map")
def runner_start_pocket_map(
    mode: str = "strict",
    python_bin: str = default_python_bin(),
    n_size: int | None = None,
    ambient_n: int | None = None,
    degrees: str | None = None,
    workers: int | None = None,
) -> None:
    """Queue the pocket-map study and run it immediately with live terminal output."""

    root = Path.cwd()
    degree_values = _parse_degree_values(degrees)
    if n_size is None and ambient_n is None and degree_values is None:
        command, metadata, name = build_pocket_map_command(python_bin=python_bin)
    else:
        if n_size is None or ambient_n is None or degree_values is None:
            raise typer.BadParameter("Scoped pocket-map runs require --n-size, --ambient-n, and --degrees.")
        command, metadata, name = build_scoped_pocket_map_command(
            python_bin=python_bin,
            n=n_size,
            N=ambient_n,
            degrees=degree_values,
        )
    if workers is not None:
        command.extend(["--workers", str(workers)])
        metadata["workers"] = workers
    _run_submitted_job_live(
        root=root,
        job_kind="pocket_map",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
    )


@runner_app.command("start-prediction-study")
def runner_start_prediction_study(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    mode: str = "strict",
    python_bin: str = default_python_bin(),
    workers: int | None = None,
) -> None:
    """Queue the prediction study and run it immediately with live terminal output."""

    root = Path.cwd()
    command, metadata, name = build_prediction_study_command(
        python_bin=python_bin,
        n=n_size,
        N=ambient_n,
        degree=degree,
    )
    if workers is not None:
        command.extend(["--workers", str(workers)])
        metadata["workers"] = workers
    _run_submitted_job_live(
        root=root,
        job_kind="prediction_study",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
    )


@runner_app.command("start-fiber-sweep")
def runner_start_fiber_sweep(
    n_size: int = typer.Option(..., "--n-size"),
    ambient_n: int = typer.Option(..., "--ambient-n"),
    degree: int = typer.Option(..., "--degree"),
    k_values: str = "1,2",
    survivor_k_values: str = "3,4,5",
    mode: str = "strict",
    python_bin: str = default_python_bin(),
) -> None:
    """Queue the fiber sweep and run it immediately with live terminal output."""

    root = Path.cwd()
    command, metadata, name = build_fiber_sweep_command(
        python_bin=python_bin,
        n=n_size,
        N=ambient_n,
        degree=degree,
        k_values=_parse_int_tuple(k_values),
        survivor_k_values=_parse_int_tuple(survivor_k_values),
    )
    _run_submitted_job_live(
        root=root,
        job_kind="fiber_sweep",
        mode=mode,
        name=name,
        command=command,
        metadata=metadata,
    )


if __name__ == "__main__":
    app()
