from gct_multiplicity_lab.backends.sage_stub import sage_available
from gct_multiplicity_lab.models import Candidate, SearchSlice

import pytest


@pytest.mark.skipif(not sage_available(), reason="Sage backend is not available.")
def test_sage_exact_backends_return_exact_coefficients() -> None:
    from gct_multiplicity_lab.det_side_filter import build_det_backend
    from gct_multiplicity_lab.hwv_closure_lab import analyze_hwv_orbit_closure
    from gct_multiplicity_lab.perm_side_probe import build_perm_backend

    candidate = Candidate(
        search_slice=SearchSlice(n=2, N=3, degree=2),
        family="fat_rows",
        partition=(4, 2),
        features={},
    )

    det_backend = build_det_backend("sage-exact")
    perm_backend = build_perm_backend("sage-exact")
    determinant = det_backend.evaluate(candidate)
    permanent = perm_backend.evaluate(candidate)

    assert determinant.exact is True
    assert determinant.details["ordinary_rectangular_kronecker"] == 1
    assert determinant.details["symmetric_rectangular_kronecker"] == 1
    assert determinant.suppression_score == 40.0

    assert permanent.exact is True
    assert permanent.details["padding_shift"] == 2
    assert permanent.details["trimmed_partition"] == [2, 2]
    assert permanent.details["unpadded_plethysm_coefficient"] == 1
    assert permanent.details["ambient_plethysm_coefficient"] == 1
    assert permanent.positivity_score == 57.447

    hwv = analyze_hwv_orbit_closure(candidate, determinant, permanent, det_backend, perm_backend)
    assert hwv.determinant_orbit_status == "present"
    assert hwv.permanent_orbit_status == "certified_nonzero"
    assert hwv.orbit_gap_status == "shared_positive"
    assert hwv.closure_status == "needs_localization_check"
    assert hwv.orbit_hwv_nonvanishing == "yes"
    assert hwv.determinant_orbit_suppression == "no"
    assert hwv.localization_status == "required"
    assert hwv.localization_method == "orbit_vs_closure_rule_v1"
    assert hwv.localization_rigor == "rule-based"
    assert hwv.boundary_method == "first_row_collapse_boundary_probe_v1"
    assert hwv.boundary_rigor == "heuristic-experimental"
    assert hwv.boundary_risk in {"low", "medium", "high"}
    assert hwv.closure_lower_bound_evidence == "weak"
    assert hwv.closure_lower_bound_method.startswith("closure_lower_bound_aggregator_v1")
    assert len(hwv.closure_subtests) == 2
    assert {subtest.subtest_name for subtest in hwv.closure_subtests} == {
        "boundary_first_row_collapse_probe_v1",
        "localization_gate_v1",
    }


@pytest.mark.skipif(not sage_available(), reason="Sage backend is not available.")
def test_sage_exact_hwv_finds_candidate_gap() -> None:
    from gct_multiplicity_lab.det_side_filter import build_det_backend
    from gct_multiplicity_lab.hwv_closure_lab import analyze_hwv_orbit_closure
    from gct_multiplicity_lab.perm_side_probe import build_perm_backend

    candidate = Candidate(
        search_slice=SearchSlice(n=3, N=5, degree=2),
        family="fat_rows|long_first_row_rect_tail",
        partition=(6, 4),
        features={},
    )

    det_backend = build_det_backend("sage-exact")
    perm_backend = build_perm_backend("sage-exact")
    determinant = det_backend.evaluate(candidate)
    permanent = perm_backend.evaluate(candidate)
    hwv = analyze_hwv_orbit_closure(candidate, determinant, permanent, det_backend, perm_backend)

    assert determinant.details["symmetric_rectangular_kronecker"] == 0
    assert permanent.details["unpadded_plethysm_coefficient"] == 1
    assert permanent.details["ambient_plethysm_coefficient"] == 1
    assert hwv.orbit_gap_status == "candidate_gap"
    assert hwv.closure_status == "needs_localization_check"
    assert hwv.orbit_hwv_nonvanishing == "yes"
    assert hwv.determinant_orbit_suppression == "yes"
    assert hwv.localization_status == "required"
    assert hwv.localization_method == "orbit_vs_closure_rule_v1"
    assert hwv.boundary_method == "first_row_collapse_boundary_probe_v1"
    assert hwv.boundary_risk in {"low", "medium", "high"}
    assert hwv.closure_lower_bound_evidence in {"weak", "strong"}
    assert hwv.fundamental_invariant_status == "uncomputed"
    assert len(hwv.closure_subtests) == 2
