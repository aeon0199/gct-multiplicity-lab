from __future__ import annotations

from dataclasses import replace

from .backends.base import DeterminantBackend, PermanentBackend
from .closure_subtests import build_closure_subtests, determinant_orbit_multiplicity, permanent_orbit_multiplicity
from .control_bench import build_control_bench
from .experiment_io import hash_payload
from .hwv_closure_lab import analyze_hwv_orbit_closure
from .models import (
    ArenaEvent,
    ArenaFamilyProfile,
    ArenaProbeResult,
    ArenaRunArtifacts,
    Candidate,
    ProbeCalibrationRecord,
)
from .partitions import shape_features, stretch_partition
from .witness_modes import trajectory_policy


def _probe_score(result: str) -> float:
    return {
        "stable": 1.0,
        "fragile": 0.5,
        "collapsed": 0.0,
        "inconclusive": 0.25,
        "not_applicable": 0.0,
        "not_available": 0.0,
    }.get(result, 0.0)


def _stretched_candidate(candidate: Candidate, factor: int) -> Candidate:
    stretched_partition = stretch_partition(candidate.partition, factor)
    row_budget = max(len(stretched_partition) + 1, len(candidate.partition) + 1)
    features = shape_features(stretched_partition, row_budget=row_budget)
    features["padding_gap"] = float(candidate.search_slice.padding_gap)
    lineage = dict(candidate.lineage)
    lineage["stretch_factor"] = factor
    return replace(
        candidate,
        partition=stretched_partition,
        features=features,
        stretch_factor=factor,
        base_partition=candidate.base_partition or candidate.partition,
        lineage=lineage,
    )


def _probe_failure_status(first_row: float | None, body: float | None) -> str:
    if first_row is None or body is None:
        return "not_run_due_to_stretch_gate"
    failed_first = first_row < 0.999
    failed_body = body < 0.999
    if not failed_first and not failed_body:
        return "survived_all_probes"
    if failed_first and failed_body:
        return "failed_multiple_probes"
    if failed_first:
        return "failed_first_row_probe"
    return "failed_body_probe"


def _degradation_slope(stretch_summary: list[dict[str, object]]) -> float:
    if len(stretch_summary) < 2:
        return 0.0
    factors = [int(item["stretch_factor"]) for item in stretch_summary]
    scores = [float(item["stretch_witness_score"]) for item in stretch_summary]
    x0 = factors[0]
    x1 = factors[-1]
    if x1 == x0:
        return 0.0
    return round((scores[-1] - scores[0]) / (x1 - x0), 3)


def _failure_signature(
    first_row: float | None,
    body: float | None,
    stretch: float,
    stretch_witness_status: str,
    probe_failure_status: str,
) -> str:
    if stretch_witness_status in {"failed_at_k1", "failed_at_k2"}:
        return "died-under-stretch"
    if stretch_witness_status == "failed_after_k2":
        return "stretch-fragile"
    if first_row is None or body is None:
        return "stretch-gated"
    if first_row >= 0.67 and body >= 0.67 and stretch >= 0.67:
        return "cross-probe survivor"
    if probe_failure_status == "failed_multiple_probes" and first_row < 0.34 and body < 0.34:
        return "multi-probe-fragile"
    if first_row < 0.34 and body >= 0.34:
        return "row-dependent"
    if body < 0.34 and first_row >= 0.34:
        return "body-brittle"
    return "probe-sensitive"


def _arena_class(
    first_row: float | None,
    body: float | None,
    stretch: float,
    stretch_witness_status: str,
) -> str:
    if stretch_witness_status in {"failed_at_k1", "failed_at_k2"}:
        return "filtered-out"
    if first_row is None or body is None:
        return "filtered-out"
    if first_row >= 0.67 and body >= 0.67 and stretch >= 0.67:
        return "theorem-target"
    if first_row >= 0.5 and body >= 0.5 and stretch >= 0.5:
        return "robust"
    if max(first_row, body, stretch) >= 0.34:
        return "probe-sensitive"
    return "mirage"


def _failure_cause(stretch_witness_status: str, probe_failure_status: str) -> str:
    if stretch_witness_status.startswith("failed_at") or stretch_witness_status == "failed_after_k2":
        return "stretch"
    if probe_failure_status == "failed_first_row_probe":
        return "row_probe"
    if probe_failure_status == "failed_body_probe":
        return "body_probe"
    if probe_failure_status == "failed_multiple_probes":
        return "mixed"
    if probe_failure_status == "survived_all_probes":
        return "none"
    return "unknown"


def _decision_hint(
    arena_class: str,
    failure_signature: str,
    stretch_witness_status: str,
    probe_failure_status: str,
    candidate_role: str,
) -> str:
    if candidate_role == "control":
        return "calibration_fixture_only"
    if arena_class == "theorem-target":
        return "promote_to_theorem_target"
    if arena_class == "robust":
        return "focus_on_shared_survival_trait"
    if stretch_witness_status == "failed_at_k1":
        return "discard_before_arena"
    if stretch_witness_status == "failed_at_k2":
        return "redesign_generator_for_k2_survival"
    if stretch_witness_status == "failed_after_k2":
        return "study_later_stretch_failure"
    if failure_signature == "stretch-fragile":
        return "deprioritize_and_study_stretch_failure"
    if probe_failure_status == "failed_multiple_probes":
        return "deprioritize_or_repair_family_structure"
    if failure_signature in {"row-dependent", "body-brittle"}:
        return "repair_generator_bias_or_deprioritize"
    if arena_class == "mirage":
        return "deprioritize_or_prove_family_fragile"
    return "keep_under_attack"


def _cross_probe_agreement(first_row_results: list[str], body_results: list[str]) -> float | None:
    if not first_row_results or not body_results:
        return None
    pairs = zip(first_row_results, body_results, strict=False)
    total = 0
    matches = 0
    for first_row_result, body_result in pairs:
        total += 1
        if first_row_result == body_result:
            matches += 1
    if total == 0:
        return None
    return round(matches / total, 3)


def _probe_survival_fraction(scores: list[float]) -> float | None:
    if not scores:
        return None
    return round(sum(scores) / len(scores), 3)


def _calibration_status(
    target_kill_fraction: float | None,
    negative_kill_fraction: float | None,
    synthetic_survival_fraction: float | None,
) -> str:
    if negative_kill_fraction is None or synthetic_survival_fraction is None:
        return "uncalibrated"
    if negative_kill_fraction < 0.25:
        return "weak_on_negatives"
    if synthetic_survival_fraction < 0.25:
        return "overdestructive"
    if target_kill_fraction is not None and target_kill_fraction > negative_kill_fraction:
        return "target_selective"
    return "balanced"


def _build_probe_calibration_records(probe_results: list[ArenaProbeResult]) -> list[ProbeCalibrationRecord]:
    if not probe_results:
        return []

    grouped: dict[str, dict[str, list[ArenaProbeResult]]] = {}
    for result in probe_results:
        grouped.setdefault(result.probe_name, {}).setdefault(result.candidate_role, []).append(result)

    calibrations: list[ProbeCalibrationRecord] = []
    for probe_name, role_map in sorted(grouped.items()):
        target_results = role_map.get("target", [])
        negative_results = [result for result in role_map.get("control", []) if result.control_kind == "negative"]
        synthetic_results = [result for result in role_map.get("control", []) if result.control_kind == "synthetic"]

        def kill_fraction(results: list[ArenaProbeResult]) -> float | None:
            if not results:
                return None
            kills = sum(1 for result in results if result.result == "collapsed")
            return round(kills / len(results), 3)

        def survival_fraction(results: list[ArenaProbeResult]) -> float | None:
            if not results:
                return None
            survivors = sum(1 for result in results if result.result in {"stable", "fragile"})
            return round(survivors / len(results), 3)

        def mean_score(results: list[ArenaProbeResult]) -> float | None:
            if not results:
                return None
            return round(sum(result.robustness_score for result in results) / len(results), 3)

        all_results = target_results + negative_results + synthetic_results
        mean_neighbors = None
        neighbor_counts = [
            int(result.metrics.get("tested_neighbor_count", 0))
            for result in all_results
            if "tested_neighbor_count" in result.metrics
        ]
        if neighbor_counts:
            mean_neighbors = round(sum(neighbor_counts) / len(neighbor_counts), 3)

        target_kill_fraction = kill_fraction(target_results)
        negative_kill_fraction = kill_fraction(negative_results)
        synthetic_survival_fraction = survival_fraction(synthetic_results)
        calibration_status = _calibration_status(
            target_kill_fraction,
            negative_kill_fraction,
            synthetic_survival_fraction,
        )
        calibrations.append(
            ProbeCalibrationRecord(
                probe_name=probe_name,
                target_probe_count=len(target_results),
                negative_control_probe_count=len(negative_results),
                synthetic_control_probe_count=len(synthetic_results),
                target_kill_fraction=target_kill_fraction,
                negative_control_kill_fraction=negative_kill_fraction,
                synthetic_control_survival_fraction=synthetic_survival_fraction,
                target_mean_score=mean_score(target_results),
                negative_control_mean_score=mean_score(negative_results),
                synthetic_control_mean_score=mean_score(synthetic_results),
                mean_tested_neighbors=mean_neighbors,
                calibration_status=calibration_status,
                notes={
                    "target_results": len(target_results),
                    "negative_controls": len(negative_results),
                    "synthetic_controls": len(synthetic_results),
                },
            )
        )
    return calibrations


def run_adversarial_closure_arena(
    candidates: list[Candidate],
    stretch_factors: tuple[int, ...],
    det_backend: DeterminantBackend,
    perm_backend: PermanentBackend,
) -> ArenaRunArtifacts:
    target_candidates = list(candidates)
    control_candidates: list[Candidate] = []
    for candidate in target_candidates:
        control_candidates.extend(build_control_bench(candidate))

    arena_candidates = target_candidates + control_candidates
    profiles: list[ArenaFamilyProfile] = []
    probe_results: list[ArenaProbeResult] = []
    events: list[ArenaEvent] = []
    event_index = 0

    def log_event(candidate: Candidate, event_type: str, event_stage: str, payload: dict[str, object], stretch_factor: int | None = None) -> None:
        nonlocal event_index
        event_index += 1
        events.append(
            ArenaEvent(
                event_index=event_index,
                candidate_id=candidate.candidate_id,
                family=candidate.family,
                family_class=candidate.family_class,
                generator_strategy=candidate.generator_strategy,
                candidate_role=candidate.candidate_role,
                control_kind=candidate.control_kind,
                stretch_factor=stretch_factor,
                event_type=event_type,
                event_stage=event_stage,
                payload=payload,
            )
        )

    manifest = {
        "arena_kernel_version": "observer_aligned_arena_v1",
        "stretch_gate_version": "witness_specific_front_door_gate_v2",
        "probe_versions": [
            "boundary_first_row_collapse_probe_v1",
            "body_diffusion_probe_v1",
        ],
        "control_generators": [
            "negative_first_row_drop_control_v1",
            "synthetic_regularized_tail_control_v1",
        ],
        "stretch_factors": list(stretch_factors),
        "witness_modes": sorted({candidate.witness_mode for candidate in arena_candidates}),
        "target_candidate_ids": [candidate.candidate_id for candidate in target_candidates],
        "control_candidate_ids": [candidate.candidate_id for candidate in control_candidates],
    }
    manifest["arena_fingerprint"] = hash_payload(manifest)

    for candidate in arena_candidates:
        log_event(
            candidate,
            event_type="candidate_selected" if candidate.candidate_role == "target" else "control_generated",
            event_stage="selection",
            payload={
                "base_partition": list(candidate.partition),
                "family": candidate.family,
                "family_class": candidate.family_class,
                "generator_strategy": candidate.generator_strategy,
                "witness_mode": candidate.witness_mode,
                "lineage": candidate.lineage,
            },
        )
        stretch_summary: list[dict[str, object]] = []
        evaluated_factors: list[tuple[int, Candidate, object, object, object]] = []

        for factor in stretch_factors:
            stretched_candidate = _stretched_candidate(candidate, factor)
            determinant = det_backend.evaluate(stretched_candidate)
            permanent = perm_backend.evaluate(stretched_candidate)
            hwv = analyze_hwv_orbit_closure(
                stretched_candidate,
                determinant,
                permanent,
            )
            witness_present = hwv.witness_present
            stretch_score = 1.0 if witness_present else 0.0
            stretch_summary.append(
                {
                    "stretch_factor": factor,
                    "partition": list(stretched_candidate.partition),
                    "witness_mode": stretched_candidate.witness_mode,
                    "orbit_gap_status": hwv.orbit_gap_status,
                    "witness_gap_label": hwv.witness_gap_label,
                    "witness_gap_value": hwv.witness_gap_value,
                    "orbit_hwv_nonvanishing": hwv.orbit_hwv_nonvanishing,
                    "witness_present": witness_present,
                    "determinant_orbit_multiplicity": determinant_orbit_multiplicity(determinant),
                    "permanent_orbit_multiplicity": permanent_orbit_multiplicity(permanent),
                    "stretch_witness_score": stretch_score,
                }
            )
            evaluated_factors.append((factor, stretched_candidate, determinant, permanent, hwv))
            log_event(
                candidate,
                event_type="stretch_checked",
                event_stage="stretch_gate",
                stretch_factor=factor,
                payload={
                    "stretched_partition": list(stretched_candidate.partition),
                    "witness_present": witness_present,
                    "witness_gap_label": hwv.witness_gap_label,
                    "witness_gap_value": hwv.witness_gap_value,
                    "orbit_gap_status": hwv.orbit_gap_status,
                    "determinant_orbit_multiplicity": determinant_orbit_multiplicity(determinant),
                    "permanent_orbit_multiplicity": permanent_orbit_multiplicity(permanent),
                },
            )

        stretch_robustness = round(
            sum(float(item["stretch_witness_score"]) for item in stretch_summary) / max(1, len(stretch_summary)),
            3,
        )
        policy = trajectory_policy(
            candidate.witness_mode,
            {
                int(item["stretch_factor"]): bool(item["witness_present"])
                for item in stretch_summary
            },
        )
        stretch_witness_status = str(policy["stretch_witness_status"])
        passed_stretch_gate = bool(policy["passed_front_door"])
        if not passed_stretch_gate:
            log_event(
                candidate,
                event_type="stretch_gate_failed",
                event_stage="stretch_gate",
                payload={
                    "stretch_witness_status": stretch_witness_status,
                    "k_first_failure": policy["k_first_failure"],
                },
            )

        first_row_robustness: float | None = None
        body_robustness: float | None = None
        first_row_results: list[str] = []
        body_results: list[str] = []
        probe_scores: list[float] = []
        if passed_stretch_gate:
            first_row_scores: list[float] = []
            body_scores: list[float] = []
            for factor, stretched_candidate, determinant, permanent, hwv in evaluated_factors:
                if not hwv.witness_present:
                    log_event(
                        candidate,
                        event_type="probe_skipped",
                        event_stage="probe",
                        stretch_factor=factor,
                        payload={"reason": "no_orbit_witness"},
                    )
                    continue
                subtests = build_closure_subtests(
                    candidate=stretched_candidate,
                    orbit_hwv_nonvanishing=hwv.orbit_hwv_nonvanishing,
                    determinant_orbit_suppression=hwv.determinant_orbit_suppression,
                    fundamental_invariant_status=hwv.fundamental_invariant_status,
                    det_backend=det_backend,
                    perm_backend=perm_backend,
                    include_body_diffusion=True,
                )
                probe_map = {
                    subtest.subtest_name: subtest
                    for subtest in subtests
                    if subtest.subtest_name in {
                        "boundary_first_row_collapse_probe_v1",
                        "body_diffusion_probe_v1",
                    }
                }
                for probe_name in ("boundary_first_row_collapse_probe_v1", "body_diffusion_probe_v1"):
                    log_event(
                        candidate,
                        event_type="probe_launched",
                        event_stage="probe",
                        stretch_factor=factor,
                        payload={"probe_name": probe_name},
                    )
                first_row_probe = probe_map["boundary_first_row_collapse_probe_v1"]
                body_probe = probe_map["body_diffusion_probe_v1"]
                first_row_score = _probe_score(first_row_probe.result)
                body_score = _probe_score(body_probe.result)
                first_row_scores.append(first_row_score)
                body_scores.append(body_score)
                first_row_results.append(first_row_probe.result)
                body_results.append(body_probe.result)
                probe_scores.extend([first_row_score, body_score])
                for summary_item in stretch_summary:
                    if int(summary_item["stretch_factor"]) == factor:
                        summary_item["first_row_result"] = first_row_probe.result
                        summary_item["body_result"] = body_probe.result
                        summary_item["combined_probe_score"] = round(max(first_row_score, body_score), 3)
                        break
                for subtest, score in (
                    (first_row_probe, first_row_score),
                    (body_probe, body_score),
                ):
                    probe_results.append(
                        ArenaProbeResult(
                            candidate_id=candidate.candidate_id,
                            family=candidate.family,
                            family_class=candidate.family_class,
                            generator_strategy=candidate.generator_strategy,
                            candidate_role=candidate.candidate_role,
                            control_kind=candidate.control_kind,
                            stretch_factor=factor,
                            target_partition=stretched_candidate.partition,
                            probe_name=subtest.subtest_name,
                            result=subtest.result,
                            robustness_score=score,
                            method=subtest.method,
                            basis=subtest.basis,
                            rigor=subtest.rigor,
                            notes=subtest.notes,
                            metrics=subtest.metrics,
                        )
                    )
                    log_event(
                        candidate,
                        event_type="probe_completed",
                        event_stage="probe",
                        stretch_factor=factor,
                        payload={
                            "probe_name": subtest.subtest_name,
                            "result": subtest.result,
                            "robustness_score": score,
                            "tested_neighbor_count": subtest.metrics.get("tested_neighbor_count"),
                        },
                    )
            if first_row_scores:
                first_row_robustness = round(sum(first_row_scores) / len(first_row_scores), 3)
            if body_scores:
                body_robustness = round(sum(body_scores) / len(body_scores), 3)

        probe_failure_status = _probe_failure_status(first_row_robustness, body_robustness)
        failure_signature = _failure_signature(
            first_row_robustness,
            body_robustness,
            stretch_robustness,
            stretch_witness_status,
            probe_failure_status,
        )
        failure_cause = _failure_cause(stretch_witness_status, probe_failure_status)
        arena_class = _arena_class(
            first_row_robustness,
            body_robustness,
            stretch_robustness,
            stretch_witness_status,
        )
        decision_hint = _decision_hint(
            arena_class,
            failure_signature,
            stretch_witness_status,
            probe_failure_status,
            candidate.candidate_role,
        )
        probe_survival_fraction = _probe_survival_fraction(probe_scores)
        cross_probe_agreement = _cross_probe_agreement(first_row_results, body_results)

        summary = {
            "stretch_summary": stretch_summary,
            "witness_trajectory": [bool(item["witness_present"]) for item in stretch_summary],
            "family_class": candidate.family_class,
            "generator_strategy": candidate.generator_strategy,
            "candidate_role": candidate.candidate_role,
            "control_kind": candidate.control_kind,
            "lineage": candidate.lineage,
            "k_first_failure": policy["k_first_failure"],
            "failure_cause": failure_cause,
            "degradation_slope": _degradation_slope(stretch_summary),
            "probe_survival_fraction": probe_survival_fraction,
            "cross_probe_agreement": cross_probe_agreement,
            "front_door_factor": policy["front_door_factor"],
            "emergence_at_front_door": policy["emergence_at_front_door"],
        }
        profiles.append(
            ArenaFamilyProfile(
                candidate_id=candidate.candidate_id,
                family=candidate.family,
                family_class=candidate.family_class,
                generator_strategy=candidate.generator_strategy,
                candidate_role=candidate.candidate_role,
                control_kind=candidate.control_kind,
                base_partition=candidate.partition,
                first_row_robustness=first_row_robustness,
                body_robustness=body_robustness,
                stretch_robustness=stretch_robustness,
                survival_vector=(first_row_robustness, body_robustness, stretch_robustness),
                witness_trajectory=tuple(bool(item["witness_present"]) for item in stretch_summary),
                stretch_witness_status=stretch_witness_status,
                probe_failure_status=probe_failure_status,
                passed_stretch_gate=passed_stretch_gate,
                k_first_failure=policy["k_first_failure"],
                failure_cause=failure_cause,
                degradation_slope=_degradation_slope(stretch_summary),
                probe_survival_fraction=probe_survival_fraction,
                cross_probe_agreement=cross_probe_agreement,
                failure_signature=failure_signature,
                arena_class=arena_class,
                decision_hint=decision_hint,
                lineage=candidate.lineage,
                summary=summary,
            )
        )
        log_event(
            candidate,
            event_type="classification_derived",
            event_stage="summary",
            payload={
                "stretch_witness_status": stretch_witness_status,
                "probe_failure_status": probe_failure_status,
                "failure_signature": failure_signature,
                "arena_class": arena_class,
                "decision_hint": decision_hint,
                "failure_cause": failure_cause,
            },
        )

    calibrations = _build_probe_calibration_records(probe_results)
    manifest["profile_count"] = len(profiles)
    manifest["probe_result_count"] = len(probe_results)
    manifest["event_count"] = len(events)
    manifest["calibration_statuses"] = {
        calibration.probe_name: calibration.calibration_status
        for calibration in calibrations
    }

    return ArenaRunArtifacts(
        profiles=tuple(profiles),
        probe_results=tuple(probe_results),
        events=tuple(events),
        calibrations=tuple(calibrations),
        manifest=manifest,
    )
