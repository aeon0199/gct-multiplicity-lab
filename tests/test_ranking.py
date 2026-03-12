from gct_multiplicity_lab.models import (
    CandidateEvaluation,
    ClosureSubtestResult,
    DeterminantSignal,
    HWVAnalysis,
    PermanentSignal,
)
from gct_multiplicity_lab.rank_candidates import summarize_evaluations


def _hwv(
    status: str,
    closure_status: str,
    orbit_gap_score: float,
    *,
    witness_mode: str = "legacy_partition_stretch",
) -> HWVAnalysis:
    orbit_nonvanishing = "yes" if status in {"candidate_gap", "shared_positive", "ratio_gap"} else "no"
    determinant_suppression = "yes" if status in {"candidate_gap", "fully_suppressed"} else "no"
    localization_status = "required" if orbit_nonvanishing == "yes" else "not_required"
    boundary_risk = "high" if status == "candidate_gap" else "low"
    closure_lower_bound_evidence = "weak" if orbit_nonvanishing == "yes" else "none"
    return HWVAnalysis(
        highest_weight=(4, 2),
        generator="test",
        witness_mode=witness_mode,
        witness_present=orbit_nonvanishing == "yes",
        witness_gap_value=orbit_gap_score,
        witness_gap_label="test-gap",
        witness_gap_basis="test witness basis",
        shape_metrics={},
        determinant_orbit_multiplicity=0,
        permanent_orbit_multiplicity=1,
        determinant_orbit_status="suppressed",
        permanent_orbit_status="certified_nonzero",
        orbit_gap_status=status,
        orbit_gap_score=orbit_gap_score,
        closure_lower_bound=0,
        closure_upper_bound=None,
        closure_status=closure_status,
        orbit_hwv_nonvanishing=orbit_nonvanishing,
        determinant_orbit_suppression=determinant_suppression,
        localization_status=localization_status,
        localization_method="orbit_vs_closure_rule_v1",
        localization_basis="test basis",
        localization_rigor="rule-based",
        boundary_risk=boundary_risk,
        boundary_method="first_row_collapse_boundary_probe_v1",
        boundary_basis="test boundary basis",
        boundary_rigor="heuristic-experimental",
        closure_lower_bound_evidence=closure_lower_bound_evidence,
        closure_lower_bound_method="closure_lower_bound_aggregator_v1",
        closure_lower_bound_basis="test lower bound basis",
        closure_lower_bound_rigor="heuristic-aggregated",
        fundamental_invariant_status="uncomputed",
        closure_subtests=(
            ClosureSubtestResult(
                subtest_name="localization_gate_v1",
                candidate_family="test",
                target_partition=(4, 2),
                object_side="paired",
                result=localization_status,
                method="orbit_vs_closure_rule_v1",
                basis="test basis",
                rigor="rule-based",
            ),
        ),
        boundary_notes={},
    )


def _evaluation(gap_score: float, hwv: HWVAnalysis) -> CandidateEvaluation:
    return CandidateEvaluation(
        candidate_id="c1",
        stretch_factor=1,
        stretched_partition=(4, 2),
        determinant=DeterminantSignal(backend="test", exact=True, suppression_score=50.0, details={}),
        permanent=PermanentSignal(backend="test", exact=True, positivity_score=50.0, details={}),
        hwv=hwv,
        gap_score=gap_score,
    )


def test_stretch_primary_ranking_prefers_k2_alive_candidate() -> None:
    candidate_gap = summarize_evaluations(
        "candidate-gap",
        [
            _evaluation(62.0, _hwv("candidate_gap", "needs_localization_check", 77.5)),
            CandidateEvaluation(
                candidate_id="c1",
                stretch_factor=2,
                stretched_partition=(8, 4),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=48.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=45.0, details={}),
                hwv=_hwv("shared_positive", "needs_localization_check", 55.0),
                gap_score=58.0,
            ),
            CandidateEvaluation(
                candidate_id="c1",
                stretch_factor=3,
                stretched_partition=(12, 6),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=44.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=40.0, details={}),
                hwv=_hwv("unresolved", "needs_localization_check", 35.0),
                gap_score=51.0,
            ),
        ],
    )
    fully_suppressed = summarize_evaluations(
        "fully-suppressed",
        [
            _evaluation(86.0, _hwv("candidate_gap", "needs_localization_check", 77.5)),
            CandidateEvaluation(
                candidate_id="c2",
                stretch_factor=2,
                stretched_partition=(8, 4),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=52.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=0.0, details={}),
                hwv=_hwv("fully_suppressed", "no_orbit_certificate", 10.0),
                gap_score=40.0,
            ),
        ],
    )

    assert candidate_gap.coefficient_rank_score < fully_suppressed.coefficient_rank_score
    assert candidate_gap.stretch_rank_score > fully_suppressed.stretch_rank_score
    assert candidate_gap.rank_score > fully_suppressed.rank_score
    assert candidate_gap.witness_present_k2 is True
    assert fully_suppressed.witness_present_k2 is False
    assert fully_suppressed.k_first_failure == 2
    assert fully_suppressed.failure_cause_summary == "stretch_at_k2"
    assert candidate_gap.localization_status_summary == "required"
    assert candidate_gap.boundary_risk_summary == "high"
    assert candidate_gap.closure_lower_bound_evidence_summary == "weak"


def test_ratio_growth_ranking_treats_k2_as_front_door() -> None:
    emerged = summarize_evaluations(
        "ratio-emerged",
        [
            CandidateEvaluation(
                candidate_id="ratio-emerged",
                stretch_factor=1,
                stretched_partition=(7, 3),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=50.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=0.0, details={}),
                hwv=_hwv("unresolved", "no_orbit_certificate", 20.0, witness_mode="ratio_growth"),
                gap_score=41.0,
            ),
            CandidateEvaluation(
                candidate_id="ratio-emerged",
                stretch_factor=2,
                stretched_partition=(14, 6),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=48.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=55.0, details={}),
                hwv=_hwv("ratio_gap", "needs_localization_check", 60.0, witness_mode="ratio_growth"),
                gap_score=72.0,
            ),
            CandidateEvaluation(
                candidate_id="ratio-emerged",
                stretch_factor=3,
                stretched_partition=(21, 9),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=45.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=50.0, details={}),
                hwv=_hwv("ratio_gap", "needs_localization_check", 58.0, witness_mode="ratio_growth"),
                gap_score=68.0,
            ),
        ],
    )
    failed = summarize_evaluations(
        "ratio-failed",
        [
            CandidateEvaluation(
                candidate_id="ratio-failed",
                stretch_factor=1,
                stretched_partition=(6, 4, 2),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=50.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=55.0, details={}),
                hwv=_hwv("ratio_gap", "needs_localization_check", 60.0, witness_mode="ratio_growth"),
                gap_score=70.0,
            ),
            CandidateEvaluation(
                candidate_id="ratio-failed",
                stretch_factor=2,
                stretched_partition=(12, 8, 4),
                determinant=DeterminantSignal(backend="test", exact=True, suppression_score=20.0, details={}),
                permanent=PermanentSignal(backend="test", exact=True, positivity_score=15.0, details={}),
                hwv=_hwv("unresolved", "no_orbit_certificate", 10.0, witness_mode="ratio_growth"),
                gap_score=18.0,
            ),
        ],
    )

    assert emerged.witness_present_k1 is False
    assert emerged.witness_present_k2 is True
    assert emerged.witness_present_k3 is True
    assert emerged.k_first_failure is None
    assert emerged.failure_cause_summary == "emerged_at_k2"
    assert failed.witness_present_k2 is False
    assert failed.k_first_failure == 2
    assert failed.failure_cause_summary == "stretch_at_k2"
    assert emerged.stretch_rank_score > failed.stretch_rank_score
    assert emerged.rank_score > failed.rank_score
