from __future__ import annotations

from statistics import mean

from .models import CandidateEvaluation, CandidateRanking, DeterminantSignal, HWVAnalysis, PermanentSignal
from .witness_modes import trajectory_policy, witness_gap


def gap_score(
    determinant: DeterminantSignal,
    permanent: PermanentSignal,
    witness_mode: str = "legacy_partition_stretch",
) -> float:
    if witness_mode == "ratio_growth":
        ratio_result = witness_gap(witness_mode, determinant, permanent)
        return round(
            35.0 * determinant.suppression_score / 100.0
            + 65.0 * min(100.0, 40.0 * float(ratio_result["value"])),
            3,
        )
    return round(
        0.57 * determinant.suppression_score + 0.43 * permanent.positivity_score,
        3,
    )


def orbit_primary_score(hwv: HWVAnalysis) -> float:
    status_bonus = {
        "candidate_gap": 120.0,
        "ratio_gap": 95.0,
        "shared_positive": 70.0,
        "unresolved": 40.0,
        "fully_suppressed": 10.0,
        "proxy_only": 0.0,
    }.get(hwv.orbit_gap_status, 0.0)
    closure_bonus = {
        "needs_localization_check": 15.0,
        "uncomputed": 2.0,
        "no_orbit_certificate": -5.0,
    }.get(hwv.closure_status, 0.0)
    localization_bonus = {
        "not_required": 12.0,
        "required": 3.0,
        "unknown": 0.0,
    }.get(hwv.localization_status, 0.0)
    boundary_bonus = {
        "low": 10.0,
        "medium": 2.0,
        "high": -6.0,
        "unknown": 0.0,
    }.get(hwv.boundary_risk, 0.0)
    lower_bound_bonus = {
        "strong": 18.0,
        "weak": 6.0,
        "none": 0.0,
    }.get(hwv.closure_lower_bound_evidence, 0.0)
    return round(
        status_bonus
        + closure_bonus
        + localization_bonus
        + boundary_bonus
        + lower_bound_bonus
        + hwv.orbit_gap_score,
        3,
    )


def _max_status(values: list[str], order: dict[str, int], default: str) -> str:
    if not values:
        return default
    return max(values, key=lambda value: order.get(value, -1))


def _witness_trajectory(evaluations: list[CandidateEvaluation]) -> dict[int, bool]:
    return {
        int(evaluation.stretch_factor): bool(evaluation.hwv.witness_present)
        for evaluation in sorted(evaluations, key=lambda item: item.stretch_factor)
    }


def _degradation_slope(witness_by_factor: dict[int, bool]) -> float:
    if len(witness_by_factor) < 2:
        return 0.0
    factors = sorted(witness_by_factor)
    first_factor = factors[0]
    last_factor = factors[-1]
    if first_factor == last_factor:
        return 0.0
    first_value = 1.0 if witness_by_factor[first_factor] else 0.0
    last_value = 1.0 if witness_by_factor[last_factor] else 0.0
    return round((last_value - first_value) / (last_factor - first_factor), 3)


def stretch_primary_score(evaluations: list[CandidateEvaluation]) -> tuple[float, dict[str, object]]:
    witness_by_factor = _witness_trajectory(evaluations)
    witness_mode = evaluations[0].hwv.witness_mode
    policy = trajectory_policy(witness_mode, witness_by_factor)
    witness_k1 = policy["witness_present_k1"]
    witness_k2 = policy["witness_present_k2"]
    witness_k3 = policy["witness_present_k3"]
    first_failure = policy["k_first_failure"]
    degradation = _degradation_slope(witness_by_factor)
    failure_cause = str(policy["failure_cause_summary"])
    score = 200.0
    if witness_mode == "ratio_growth":
        score += 15.0 if witness_k1 else 0.0
        score += 180.0 if witness_k2 else -120.0
        if witness_k3 is True:
            score += 95.0
        elif witness_k3 is False:
            score -= 30.0
        if bool(policy["emergence_at_front_door"]):
            score += 25.0
        if first_failure is None:
            score += 30.0
        elif first_failure == 3:
            score += 8.0
        elif first_failure == 2:
            score -= 30.0
    else:
        score += 35.0 if witness_k1 else -80.0
        score += 160.0 if witness_k2 else -70.0
        if witness_k3 is True:
            score += 80.0
        elif witness_k3 is False:
            score -= 12.0
        if first_failure is None:
            score += 30.0
        elif first_failure == 3:
            score += 12.0
        elif first_failure == 2:
            score -= 18.0
        elif first_failure == 1:
            score -= 40.0
    score += 45.0 * degradation
    score += max(evaluation.hwv.orbit_gap_score for evaluation in evaluations) * 0.25
    return round(score, 3), {
        "witness_present_k1": witness_k1,
        "witness_present_k2": witness_k2,
        "witness_present_k3": witness_k3,
        "k_first_failure": first_failure,
        "degradation_slope": degradation,
        "failure_cause_summary": failure_cause,
    }


def summarize_evaluations(
    candidate_id: str, evaluations: list[CandidateEvaluation]
) -> CandidateRanking:
    gaps = [evaluation.gap_score for evaluation in evaluations]
    orbit_gaps = [evaluation.hwv.orbit_gap_score for evaluation in evaluations]
    orbit_primary_scores = [orbit_primary_score(evaluation.hwv) for evaluation in evaluations]
    stretch_rank_score, stretch_summary = stretch_primary_score(evaluations)
    monotone_steps = 0
    for previous, current in zip(gaps, gaps[1:]):
        if current >= previous:
            monotone_steps += 1
    monotone_ratio = 1.0 if len(gaps) <= 1 else monotone_steps / (len(gaps) - 1)
    best_evaluation = max(evaluations, key=lambda evaluation: orbit_primary_score(evaluation.hwv))
    closure_status_summary = _max_status(
        [evaluation.hwv.closure_status for evaluation in evaluations],
        {
            "needs_localization_check": 3,
            "uncomputed": 2,
            "no_orbit_certificate": 1,
        },
        default=best_evaluation.hwv.closure_status,
    )
    localization_status_summary = _max_status(
        [evaluation.hwv.localization_status for evaluation in evaluations],
        {"required": 2, "unknown": 1, "not_required": 0},
        default=best_evaluation.hwv.localization_status,
    )
    boundary_risk_summary = _max_status(
        [evaluation.hwv.boundary_risk for evaluation in evaluations],
        {"high": 3, "medium": 2, "low": 1, "unknown": 0},
        default=best_evaluation.hwv.boundary_risk,
    )
    closure_lower_bound_evidence_summary = _max_status(
        [evaluation.hwv.closure_lower_bound_evidence for evaluation in evaluations],
        {"strong": 2, "weak": 1, "none": 0},
        default=best_evaluation.hwv.closure_lower_bound_evidence,
    )
    coefficient_rank_score = round(mean(gaps) + 0.30 * min(gaps) + 12.0 * monotone_ratio, 3)
    orbit_rank_score = round(max(orbit_primary_scores), 3)
    rank_score = round(
        0.55 * stretch_rank_score + 0.30 * orbit_rank_score + 0.15 * coefficient_rank_score,
        3,
    )
    return CandidateRanking(
        candidate_id=candidate_id,
        witness_mode=best_evaluation.hwv.witness_mode,
        rank_score=rank_score,
        stretch_rank_score=stretch_rank_score,
        coefficient_rank_score=coefficient_rank_score,
        orbit_rank_score=orbit_rank_score,
        mean_gap=round(mean(gaps), 3),
        min_gap=round(min(gaps), 3),
        monotone_ratio=round(monotone_ratio, 3),
        evaluations=tuple(evaluations),
        witness_present_k1=stretch_summary["witness_present_k1"],
        witness_present_k2=stretch_summary["witness_present_k2"],
        witness_present_k3=stretch_summary["witness_present_k3"],
        k_first_failure=stretch_summary["k_first_failure"],
        degradation_slope=stretch_summary["degradation_slope"],
        failure_cause_summary=stretch_summary["failure_cause_summary"],
        orbit_gap_peak=round(max(orbit_gaps), 3),
        orbit_gap_status=best_evaluation.hwv.orbit_gap_status,
        closure_status_summary=closure_status_summary,
        localization_status_summary=localization_status_summary,
        boundary_risk_summary=boundary_risk_summary,
        closure_lower_bound_evidence_summary=closure_lower_bound_evidence_summary,
    )
