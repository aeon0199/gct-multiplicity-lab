from gct_multiplicity_lab.backends.sage_stub import sage_available
from gct_multiplicity_lab.det_side_filter import build_det_backend
from gct_multiplicity_lab.hwv_closure_lab import analyze_hwv_orbit_closure
from gct_multiplicity_lab.models import Candidate, SearchSlice
from gct_multiplicity_lab.perm_side_probe import build_perm_backend
from gct_multiplicity_lab.witness_modes import trajectory_policy

import pytest


def _candidate(partition: tuple[int, ...], *, witness_mode: str, stretch_factor: int) -> Candidate:
    base_partition = tuple(int(value // max(1, stretch_factor)) for value in partition)
    return Candidate(
        search_slice=SearchSlice(n=3, N=5, degree=2),
        family="fat_rows|long_first_row_rect_tail",
        partition=partition,
        features={},
        witness_mode=witness_mode,
        stretch_factor=stretch_factor,
        base_partition=base_partition,
        lineage={"witness_mode": witness_mode, "stretch_factor": stretch_factor, "base_partition": list(base_partition)},
    )


@pytest.mark.skipif(not sage_available(), reason="Sage backend is not available.")
def test_degree_coupled_witness_changes_effective_degree_and_det_mass() -> None:
    det_backend = build_det_backend("sage-exact")
    perm_backend = build_perm_backend("sage-exact")

    legacy = _candidate((12, 8), witness_mode="legacy_partition_stretch", stretch_factor=2)
    coupled = _candidate((12, 8), witness_mode="degree_coupled_stretch", stretch_factor=2)

    legacy_det = det_backend.evaluate(legacy)
    legacy_perm = perm_backend.evaluate(legacy)
    coupled_det = det_backend.evaluate(coupled)
    coupled_perm = perm_backend.evaluate(coupled)

    assert legacy_det.details["effective_degree"] == 2
    assert coupled_det.details["effective_degree"] == 4
    assert legacy_det.details["symmetric_rectangular_kronecker"] == 0
    assert coupled_det.details["symmetric_rectangular_kronecker"] > 0
    assert legacy_perm.details["padding_shift"] == 4
    assert coupled_perm.details["padding_shift"] == 8


@pytest.mark.skipif(not sage_available(), reason="Sage backend is not available.")
def test_ratio_and_no_padding_witnesses_report_distinct_gap_semantics() -> None:
    det_backend = build_det_backend("sage-exact")
    perm_backend = build_perm_backend("sage-exact")

    ratio_candidate = _candidate((12, 8), witness_mode="ratio_growth", stretch_factor=2)
    no_padding_candidate = _candidate((12, 8), witness_mode="no_padding_control", stretch_factor=2)

    ratio_hwv = analyze_hwv_orbit_closure(
        ratio_candidate,
        det_backend.evaluate(ratio_candidate),
        perm_backend.evaluate(ratio_candidate),
        det_backend,
        perm_backend,
    )
    no_padding_perm = perm_backend.evaluate(no_padding_candidate)

    assert ratio_hwv.witness_mode == "ratio_growth"
    assert ratio_hwv.witness_gap_label in {"ratio-gap", "ratio-not-favorable"}
    assert isinstance(ratio_hwv.witness_present, bool)
    assert no_padding_perm.details["padding_shift"] == 0
    assert no_padding_perm.details["ambient_plethysm_coefficient"] == no_padding_perm.details[
        "unpadded_plethysm_coefficient"
    ]


def test_ratio_growth_trajectory_policy_uses_k2_front_door() -> None:
    emerged = trajectory_policy("ratio_growth", {1: False, 2: True, 3: True})
    collapsed = trajectory_policy("ratio_growth", {1: True, 2: False, 3: False})
    later_failure = trajectory_policy("ratio_growth", {1: False, 2: True, 3: False})

    assert emerged["passed_front_door"] is True
    assert emerged["k_first_failure"] is None
    assert emerged["failure_cause_summary"] == "emerged_at_k2"
    assert emerged["emergence_at_front_door"] is True

    assert collapsed["passed_front_door"] is False
    assert collapsed["k_first_failure"] == 2
    assert collapsed["stretch_witness_status"] == "failed_at_k2"

    assert later_failure["passed_front_door"] is True
    assert later_failure["k_first_failure"] == 3
    assert later_failure["stretch_witness_status"] == "failed_after_k2"
