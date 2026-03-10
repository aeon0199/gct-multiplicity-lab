from pathlib import Path

from gct_multiplicity_lab.adversarial_closure_arena import _build_probe_calibration_records
from gct_multiplicity_lab.models import ArenaProbeResult
from gct_multiplicity_lab.storage import ResultStore


def _probe_result(candidate_role: str, control_kind: str | None, result: str, score: float) -> ArenaProbeResult:
    suffix = control_kind or candidate_role
    return ArenaProbeResult(
        candidate_id=f"c-{suffix}",
        family="test-family",
        family_class="test-class" if candidate_role == "target" else f"control::{control_kind}",
        generator_strategy="test-generator",
        candidate_role=candidate_role,
        control_kind=control_kind,
        stretch_factor=1,
        target_partition=(6, 4),
        probe_name="body_diffusion_probe_v1",
        result=result,
        robustness_score=score,
        method="body_diffusion_probe_v1",
        basis="test basis",
        rigor="heuristic-experimental",
        metrics={"tested_neighbor_count": 4},
    )


def test_probe_calibration_records_and_storage(tmp_path: Path) -> None:
    results = [
        _probe_result("target", None, "collapsed", 0.0),
        _probe_result("target", None, "fragile", 0.5),
        _probe_result("control", "negative", "collapsed", 0.0),
        _probe_result("control", "synthetic", "stable", 1.0),
    ]
    calibrations = _build_probe_calibration_records(results)
    assert len(calibrations) == 1
    calibration = calibrations[0]
    assert calibration.probe_name == "body_diffusion_probe_v1"
    assert calibration.target_probe_count == 2
    assert calibration.negative_control_probe_count == 1
    assert calibration.synthetic_control_probe_count == 1
    assert calibration.target_kill_fraction == 0.5
    assert calibration.negative_control_kill_fraction == 1.0
    assert calibration.synthetic_control_survival_fraction == 1.0

    store = ResultStore(tmp_path / "calibration.duckdb")
    try:
        arena_run_id = store.start_arena_run(
            source_run_id="source-run",
            scan_name="test-scan",
            top_family_count=1,
            stretch_factors=(1, 2),
            manifest={"arena_fingerprint": "test"},
        )
        store.store_probe_calibration(arena_run_id, calibrations)
        frame = store.arena_calibration_table(arena_run_id)
        assert not frame.empty
        assert "probe_name" in frame.columns
        assert frame.iloc[0]["target_probe_count"] == 2
    finally:
        store.close()
