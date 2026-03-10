from pathlib import Path

from gct_multiplicity_lab.candidate_generator import generate_candidates, iter_search_slices
from gct_multiplicity_lab.det_side_filter import build_det_backend
from gct_multiplicity_lab.models import ScanConfig
from gct_multiplicity_lab.perm_side_probe import build_perm_backend
from gct_multiplicity_lab.rank_candidates import summarize_evaluations
from gct_multiplicity_lab.storage import ResultStore
from gct_multiplicity_lab.stretch_ray_runner import evaluate_stretch_ray


def _config(tmp_path: Path) -> ScanConfig:
    return ScanConfig(
        scan_name="test-scan",
        n_values=(3,),
        n_max_factor=1,
        degree_values=(2,),
        stretch_factors=(1, 2),
        max_rows=5,
        min_first_row_ratio=0.4,
        families=("hook_plus_block", "fat_rows", "long_first_row_rect_tail"),
        det_backend="structural-proxy",
        perm_backend="structural-proxy",
        database_path=tmp_path / "results.duckdb",
        markdown_report_path=tmp_path / "report.md",
        plot_path=tmp_path / "plot.png",
    )


def test_pipeline_roundtrip(tmp_path: Path) -> None:
    config = _config(tmp_path)
    det_backend = build_det_backend(config.det_backend)
    perm_backend = build_perm_backend(config.perm_backend)
    search_slice = iter_search_slices(config)[0]
    candidates = generate_candidates(search_slice, config)
    assert candidates

    store = ResultStore(config.database_path)
    try:
        run_id = store.start_run(config)
        candidate = candidates[0]
        store.store_candidate(run_id, candidate)
        evaluations = evaluate_stretch_ray(
            candidate=candidate,
            stretch_factors=config.stretch_factors,
            det_backend=det_backend,
            perm_backend=perm_backend,
            row_budget=config.max_rows,
        )
        assert len(evaluations) == 2
        for evaluation in evaluations:
            store.store_evaluation(run_id, evaluation)
        ranking = summarize_evaluations(candidate.candidate_id, evaluations)
        assert ranking.rank_score > 0
        assert ranking.orbit_gap_peak >= 0
        store.store_ranking(run_id, ranking)
        frame = store.top_candidates(run_id, limit=5)
        assert not frame.empty
        assert "family_class" in frame.columns
        assert "generator_strategy" in frame.columns
        assert "stretch_rank_score" in frame.columns
        assert "witness_present_k2" in frame.columns
        assert "k_first_failure" in frame.columns
        assert "orbit_gap_peak" in frame.columns
        assert "localization_status_summary" in frame.columns
        assert "boundary_risk_summary" in frame.columns
        benchmark_frame = store.benchmark_comparison_table(run_id)
        assert not benchmark_frame.empty
        assert "mean_stretch_rank_score" in benchmark_frame.columns
        hwv_frame = store.top_hwv_evaluations(run_id, limit=5)
        assert not hwv_frame.empty
        assert "closure_status" in hwv_frame.columns
        assert "localization_status" in hwv_frame.columns
        assert "boundary_risk" in hwv_frame.columns
        assert "localization_method" in hwv_frame.columns
        assert "boundary_method" in hwv_frame.columns
        closure_subtest_frame = store.top_closure_subtests(run_id, limit=5)
        assert not closure_subtest_frame.empty
        assert "subtest_name" in closure_subtest_frame.columns
        assert "artifact_path" in closure_subtest_frame.columns
    finally:
        store.close()
