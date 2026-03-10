from pathlib import Path

from gct_multiplicity_lab.adversarial_closure_arena import run_adversarial_closure_arena
from gct_multiplicity_lab.det_side_filter import build_det_backend
from gct_multiplicity_lab.models import Candidate, SearchSlice
from gct_multiplicity_lab.partitions import shape_features
from gct_multiplicity_lab.perm_side_probe import build_perm_backend
from gct_multiplicity_lab.storage import ResultStore


def _candidate() -> Candidate:
    partition = (6, 2)
    features = shape_features(partition, row_budget=5)
    features["padding_gap"] = 1.0
    return Candidate(
        search_slice=SearchSlice(n=3, N=4, degree=2),
        family="fat_rows",
        partition=partition,
        features=features,
    )


def test_arena_profiles_and_storage_roundtrip(tmp_path: Path) -> None:
    candidate = _candidate()
    det_backend = build_det_backend("structural-proxy")
    perm_backend = build_perm_backend("structural-proxy")

    artifacts = run_adversarial_closure_arena(
        candidates=[candidate],
        stretch_factors=(1, 2),
        det_backend=det_backend,
        perm_backend=perm_backend,
    )

    profiles = list(artifacts.profiles)
    probe_results = list(artifacts.probe_results)
    assert len(profiles) >= 1
    target_profiles = [profile for profile in profiles if profile.candidate_role == "target"]
    control_profiles = [profile for profile in profiles if profile.candidate_role == "control"]
    assert len(target_profiles) == 1
    assert len(control_profiles) >= 1
    assert len(artifacts.events) > 0
    profile = target_profiles[0]
    assert profile.stretch_witness_status == "failed_at_k1"
    assert profile.probe_failure_status == "not_run_due_to_stretch_gate"
    assert profile.passed_stretch_gate is False
    assert profile.failure_signature == "died-under-stretch"
    assert profile.arena_class == "filtered-out"
    assert profile.survival_vector == (None, None, 0.0)
    assert profile.k_first_failure == 1
    assert profile.failure_cause == "stretch"
    assert profile.candidate_role == "target"

    store = ResultStore(tmp_path / "arena.duckdb")
    try:
        arena_run_id = store.start_arena_run(
            source_run_id="source-run",
            scan_name="test-scan",
            top_family_count=1,
            stretch_factors=(1, 2),
            manifest=artifacts.manifest,
        )
        store.store_arena_probe_results(arena_run_id, probe_results)
        store.store_arena_profiles(arena_run_id, profiles)
        store.store_arena_events(arena_run_id, list(artifacts.events))
        store.store_probe_calibration(arena_run_id, list(artifacts.calibrations))

        profile_frame = store.top_arena_profiles(arena_run_id, limit=5)
        probe_frame = store.arena_probe_table(arena_run_id, limit=10)
        event_frame = store.arena_event_table(arena_run_id, limit=20)
        calibration_frame = store.arena_calibration_table(arena_run_id)

        assert not profile_frame.empty
        assert "candidate_role" in profile_frame.columns
        assert "k_first_failure" in profile_frame.columns
        assert "autopsy_path" in profile_frame.columns
        assert not event_frame.empty
        assert "event_type" in event_frame.columns
        assert "probe_name" in probe_frame.columns or probe_frame.empty
        assert "probe_name" in calibration_frame.columns or calibration_frame.empty
        assert "failure_signature" in profile_frame.columns
        assert "stretch_witness_status" in profile_frame.columns
        assert "probe_failure_status" in profile_frame.columns
    finally:
        store.close()
