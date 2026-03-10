from __future__ import annotations

from dataclasses import replace

from .backends.base import DeterminantBackend, PermanentBackend
from .models import Candidate, ClosureSubtestResult, DeterminantSignal, Partition, PermanentSignal
from .partitions import normalize_partition, partition_text, shape_features


def determinant_orbit_multiplicity(signal: DeterminantSignal) -> int | None:
    if not signal.exact:
        return None
    for key in ("symmetric_rectangular_kronecker", "ordinary_rectangular_kronecker"):
        value = signal.details.get(key)
        if value is not None:
            return int(value)
    return None


def permanent_orbit_multiplicity(signal: PermanentSignal) -> int | None:
    if not signal.exact:
        return None
    values = [
        signal.details.get("unpadded_plethysm_coefficient"),
        signal.details.get("ambient_plethysm_coefficient"),
    ]
    present = [int(value) for value in values if value is not None]
    return None if not present else max(present)


def _boundary_probe_neighbors(
    partition: Partition,
    *,
    max_transfer: int = 2,
    max_neighbors: int = 4,
) -> list[Partition]:
    if not partition or partition[0] <= 1:
        return []

    base = list(partition)
    neighbors: list[Partition] = []
    seen: set[Partition] = set()
    target_indices = list(range(1, len(base) + 1))

    for transfer in range(1, max_transfer + 1):
        if base[0] <= transfer:
            break
        for target in target_indices:
            trial = base[:] + ([0] if target == len(base) else [])
            trial[0] -= transfer
            trial[target] += transfer
            normalized = normalize_partition(trial)
            if normalized == partition or normalized in seen:
                continue
            seen.add(normalized)
            neighbors.append(normalized)
            if len(neighbors) >= max_neighbors:
                return neighbors
    return neighbors


def _candidate_with_partition(candidate: Candidate, partition: Partition) -> Candidate:
    row_budget = max(len(partition) + 1, len(candidate.partition) + 1)
    features = shape_features(partition, row_budget=row_budget)
    features["padding_gap"] = float(candidate.search_slice.padding_gap)
    return replace(candidate, partition=partition, features=features)


def _body_diffusion_neighbors(partition: Partition, *, max_neighbors: int = 4) -> list[Partition]:
    if len(partition) < 2:
        return []

    first_row = partition[0]
    tail = list(partition[1:])
    neighbors: list[Partition] = []
    seen: set[Partition] = set()

    def add_tail_variant(parts: list[int]) -> None:
        normalized = normalize_partition([first_row] + parts)
        if normalized != partition and normalized not in seen:
            seen.add(normalized)
            neighbors.append(normalized)

    for index, value in enumerate(tail):
        if value <= 1:
            continue
        half = value // 2
        remainder = value - half
        split_parts = tail[:index] + [remainder, half] + tail[index + 1 :]
        add_tail_variant(split_parts)
        if len(neighbors) >= max_neighbors:
            return neighbors

        hook_parts = tail[:index] + [value - 1, 1] + tail[index + 1 :]
        add_tail_variant(hook_parts)
        if len(neighbors) >= max_neighbors:
            return neighbors

    if len(tail) >= 2:
        merged = tail[:]
        merged[0] += merged[-1]
        del merged[-1]
        add_tail_variant(merged)
        if len(neighbors) >= max_neighbors:
            return neighbors

        balanced = tail[:]
        largest = max(range(len(balanced)), key=balanced.__getitem__)
        smallest = min(range(len(balanced)), key=balanced.__getitem__)
        if balanced[largest] - balanced[smallest] > 1:
            balanced[largest] -= 1
            balanced[smallest] += 1
            add_tail_variant(balanced)

    return neighbors[:max_neighbors]


def _localization_gate_subtest(
    candidate: Candidate,
    orbit_hwv_nonvanishing: str,
    fundamental_invariant_status: str,
) -> ClosureSubtestResult:
    if orbit_hwv_nonvanishing == "yes":
        if fundamental_invariant_status in {"certified_nonvanishing", "not_needed"}:
            result = "not_required"
            basis = (
                "Orbit-side HWV nonvanishing is present and a nonvanishing fundamental-invariant witness "
                "is already recorded."
            )
        else:
            result = "required"
            basis = (
                "Orbit-side HWV nonvanishing is present, but no fundamental-invariant witness is recorded, "
                "so closure transfer remains localization-sensitive."
            )
    elif orbit_hwv_nonvanishing == "no":
        result = "not_required"
        basis = "No orbit-side HWV witness was found, so there is no closure transfer to protect."
    else:
        result = "unknown"
        basis = "Orbit-side HWV nonvanishing is unresolved, so localization dependence cannot be classified."

    return ClosureSubtestResult(
        subtest_name="localization_gate_v1",
        candidate_family=candidate.family,
        target_partition=candidate.partition,
        object_side="paired",
        result=result,
        method="orbit_vs_closure_rule_v1",
        basis=basis,
        rigor="rule-based",
        notes={"fundamental_invariant_status": fundamental_invariant_status},
        metrics={},
    )


def _boundary_probe_subtest(
    candidate: Candidate,
    determinant_orbit_suppression: str,
    orbit_hwv_nonvanishing: str,
    det_backend: DeterminantBackend | None,
    perm_backend: PermanentBackend | None,
) -> ClosureSubtestResult:
    method = "first_row_collapse_boundary_probe_v1"
    rigor = "heuristic-experimental"
    target_partition = candidate.partition

    if orbit_hwv_nonvanishing != "yes":
        return ClosureSubtestResult(
            subtest_name="boundary_first_row_collapse_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="not_applicable",
            method=method,
            basis="No orbit-side HWV witness is available to stress-test against boundary degenerations.",
            rigor="procedural",
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    if det_backend is None or perm_backend is None or not det_backend.exact or not perm_backend.exact:
        return ClosureSubtestResult(
            subtest_name="boundary_first_row_collapse_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="not_available",
            method=method,
            basis="The boundary probe requires exact determinant and permanent backends.",
            rigor="not_available",
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    neighbors = _boundary_probe_neighbors(
        candidate.partition,
        max_transfer=max(1, min(2, candidate.search_slice.padding_gap + 1)),
    )
    if not neighbors:
        return ClosureSubtestResult(
            subtest_name="boundary_first_row_collapse_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="inconclusive",
            method=method,
            basis="No valid first-row-collapse neighbors were generated for this partition.",
            rigor=rigor,
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    tested_neighbors: list[dict[str, object]] = []
    witness_survival_count = 0
    determinant_suppression_count = 0
    gap_survival_count = 0

    for neighbor in neighbors:
        neighbor_candidate = _candidate_with_partition(candidate, neighbor)
        neighbor_det = det_backend.evaluate(neighbor_candidate)
        neighbor_perm = perm_backend.evaluate(neighbor_candidate)
        det_multiplicity = determinant_orbit_multiplicity(neighbor_det)
        perm_multiplicity = permanent_orbit_multiplicity(neighbor_perm)
        perm_survives = perm_multiplicity is not None and perm_multiplicity > 0
        det_suppressed = det_multiplicity is not None and det_multiplicity == 0
        gap_survives = perm_survives and det_suppressed
        witness_survival_count += int(perm_survives)
        determinant_suppression_count += int(det_suppressed)
        gap_survival_count += int(gap_survives)
        tested_neighbors.append(
            {
                "partition": list(neighbor),
                "partition_text": partition_text(neighbor),
                "determinant_orbit_multiplicity": det_multiplicity,
                "permanent_orbit_multiplicity": perm_multiplicity,
                "perm_witness_survives": perm_survives,
                "determinant_suppressed": det_suppressed,
                "gap_survives": gap_survives,
            }
        )

    tested_count = len(tested_neighbors)
    if witness_survival_count == tested_count:
        result = "stable"
    elif witness_survival_count > 0:
        result = "fragile"
    else:
        result = "collapsed"

    basis = (
        f"Tested {tested_count} first-row-collapse neighbors; the permanent-side witness survived on "
        f"{witness_survival_count}, determinant-side suppression held on {determinant_suppression_count}, "
        f"and the full candidate-gap pattern survived on {gap_survival_count}."
    )
    if determinant_orbit_suppression == "no":
        basis += " Baseline determinant suppression was absent, so the probe is tracking witness survival more than obstruction strength."

    return ClosureSubtestResult(
        subtest_name="boundary_first_row_collapse_probe_v1",
        candidate_family=candidate.family,
        target_partition=target_partition,
        object_side="padded_perm",
        result=result,
        method=method,
        basis=basis,
        rigor=rigor,
        notes={"tested_neighbors": tested_neighbors},
        metrics={
            "tested_neighbor_count": tested_count,
            "witness_survival_count": witness_survival_count,
            "determinant_suppression_count": determinant_suppression_count,
            "gap_survival_count": gap_survival_count,
        },
    )


def _body_diffusion_probe_subtest(
    candidate: Candidate,
    orbit_hwv_nonvanishing: str,
    det_backend: DeterminantBackend | None,
    perm_backend: PermanentBackend | None,
) -> ClosureSubtestResult:
    method = "body_diffusion_probe_v1"
    rigor = "heuristic-experimental"
    target_partition = candidate.partition

    if orbit_hwv_nonvanishing != "yes":
        return ClosureSubtestResult(
            subtest_name="body_diffusion_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="not_applicable",
            method=method,
            basis="No orbit-side HWV witness is available to stress-test under body diffusion.",
            rigor="procedural",
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    if det_backend is None or perm_backend is None or not det_backend.exact or not perm_backend.exact:
        return ClosureSubtestResult(
            subtest_name="body_diffusion_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="not_available",
            method=method,
            basis="The body-diffusion probe requires exact determinant and permanent backends.",
            rigor="not_available",
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    neighbors = _body_diffusion_neighbors(candidate.partition)
    if not neighbors:
        return ClosureSubtestResult(
            subtest_name="body_diffusion_probe_v1",
            candidate_family=candidate.family,
            target_partition=target_partition,
            object_side="padded_perm",
            result="inconclusive",
            method=method,
            basis="No valid body-diffusion neighbors were generated for this partition.",
            rigor=rigor,
            notes={},
            metrics={"tested_neighbor_count": 0},
        )

    tested_neighbors: list[dict[str, object]] = []
    witness_survival_count = 0
    gap_survival_count = 0

    for neighbor in neighbors:
        neighbor_candidate = _candidate_with_partition(candidate, neighbor)
        neighbor_det = det_backend.evaluate(neighbor_candidate)
        neighbor_perm = perm_backend.evaluate(neighbor_candidate)
        det_multiplicity = determinant_orbit_multiplicity(neighbor_det)
        perm_multiplicity = permanent_orbit_multiplicity(neighbor_perm)
        perm_survives = perm_multiplicity is not None and perm_multiplicity > 0
        det_suppressed = det_multiplicity is not None and det_multiplicity == 0
        gap_survives = perm_survives and det_suppressed
        witness_survival_count += int(perm_survives)
        gap_survival_count += int(gap_survives)
        tested_neighbors.append(
            {
                "partition": list(neighbor),
                "partition_text": partition_text(neighbor),
                "determinant_orbit_multiplicity": det_multiplicity,
                "permanent_orbit_multiplicity": perm_multiplicity,
                "perm_witness_survives": perm_survives,
                "gap_survives": gap_survives,
            }
        )

    tested_count = len(tested_neighbors)
    if witness_survival_count == tested_count:
        result = "stable"
    elif witness_survival_count > 0:
        result = "fragile"
    else:
        result = "collapsed"

    basis = (
        f"Tested {tested_count} body-diffusion neighbors; the permanent-side witness survived on "
        f"{witness_survival_count} and the full candidate-gap pattern survived on {gap_survival_count}."
    )
    return ClosureSubtestResult(
        subtest_name="body_diffusion_probe_v1",
        candidate_family=candidate.family,
        target_partition=target_partition,
        object_side="padded_perm",
        result=result,
        method=method,
        basis=basis,
        rigor=rigor,
        notes={"tested_neighbors": tested_neighbors},
        metrics={
            "tested_neighbor_count": tested_count,
            "witness_survival_count": witness_survival_count,
            "gap_survival_count": gap_survival_count,
        },
    )


def build_closure_subtests(
    candidate: Candidate,
    orbit_hwv_nonvanishing: str,
    determinant_orbit_suppression: str,
    fundamental_invariant_status: str,
    det_backend: DeterminantBackend | None = None,
    perm_backend: PermanentBackend | None = None,
    include_body_diffusion: bool = False,
) -> tuple[ClosureSubtestResult, ...]:
    subtests = [
        _localization_gate_subtest(
            candidate=candidate,
            orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
            fundamental_invariant_status=fundamental_invariant_status,
        ),
        _boundary_probe_subtest(
            candidate=candidate,
            determinant_orbit_suppression=determinant_orbit_suppression,
            orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
            det_backend=det_backend,
            perm_backend=perm_backend,
        ),
    ]
    if include_body_diffusion:
        subtests.append(
            _body_diffusion_probe_subtest(
                candidate=candidate,
                orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
                det_backend=det_backend,
                perm_backend=perm_backend,
            )
        )
    return tuple(subtests)


def derive_closure_evidence(
    subtests: tuple[ClosureSubtestResult, ...],
    orbit_hwv_nonvanishing: str,
    determinant_orbit_suppression: str,
) -> dict[str, str]:
    lookup = {subtest.subtest_name: subtest for subtest in subtests}
    localization = lookup.get("localization_gate_v1")
    boundary = lookup.get("boundary_first_row_collapse_probe_v1")

    localization_status = "unknown" if localization is None else localization.result
    localization_method = "uncomputed" if localization is None else localization.method
    localization_basis = "Localization gate was not run." if localization is None else localization.basis
    localization_rigor = "uncomputed" if localization is None else localization.rigor

    if orbit_hwv_nonvanishing == "no":
        boundary_risk = "low"
        boundary_method = (
            "orbit_certificate_gate_v1" if boundary is None else boundary.method
        )
        boundary_basis = (
            "No orbit-side HWV witness was found, so boundary fragility is not active."
            if boundary is None
            else boundary.basis
        )
        boundary_rigor = "rule-based" if boundary is None else boundary.rigor
        closure_lower_bound_evidence = "none"
        closure_lower_bound_basis = "No orbit-side witness means there is no closure lower-bound signal to transfer."
        closure_lower_bound_rigor = "rule-based"
    elif orbit_hwv_nonvanishing != "yes":
        boundary_risk = "unknown" if boundary is None else (
            "unknown" if boundary.result in {"not_available", "inconclusive"} else "high"
        )
        boundary_method = "uncomputed" if boundary is None else boundary.method
        boundary_basis = "Boundary probe was not run." if boundary is None else boundary.basis
        boundary_rigor = "uncomputed" if boundary is None else boundary.rigor
        closure_lower_bound_evidence = "none"
        closure_lower_bound_basis = "Closure lower-bound evidence is unavailable without orbit-side HWV nonvanishing."
        closure_lower_bound_rigor = "rule-based"
    else:
        boundary_result = "not_available" if boundary is None else boundary.result
        gap_survival_count = 0 if boundary is None else int(boundary.metrics.get("gap_survival_count", 0))
        tested_neighbor_count = 0 if boundary is None else int(boundary.metrics.get("tested_neighbor_count", 0))
        if boundary_result == "stable":
            boundary_risk = "low" if gap_survival_count == tested_neighbor_count else "medium"
            if determinant_orbit_suppression == "yes" and gap_survival_count == tested_neighbor_count:
                closure_lower_bound_evidence = "strong"
            else:
                closure_lower_bound_evidence = "weak"
        elif boundary_result == "fragile":
            boundary_risk = "high"
            closure_lower_bound_evidence = "weak"
        elif boundary_result == "collapsed":
            boundary_risk = "high"
            closure_lower_bound_evidence = "none"
        else:
            boundary_risk = "unknown"
            closure_lower_bound_evidence = "weak" if localization_status == "required" else "none"

        boundary_method = "uncomputed" if boundary is None else boundary.method
        boundary_basis = "Boundary probe was not run." if boundary is None else boundary.basis
        boundary_rigor = "uncomputed" if boundary is None else boundary.rigor
        closure_lower_bound_basis = (
            "No boundary probe result is available; the current lower-bound label is only carrying forward the orbit witness."
            if boundary is None or boundary.result in {"not_available", "inconclusive"}
            else (
                f"Derived from orbit-side HWV nonvanishing plus boundary probe result `{boundary.result}` "
                f"over {tested_neighbor_count} tested first-row-collapse neighbors."
            )
        )
        closure_lower_bound_rigor = (
            "speculative"
            if boundary is None or boundary.result in {"not_available", "inconclusive"}
            else "heuristic-aggregated"
        )

    closure_lower_bound_method = (
        "closure_lower_bound_aggregator_v1"
        if boundary is None
        else f"closure_lower_bound_aggregator_v1 + {boundary.method}"
    )
    return {
        "localization_status": localization_status,
        "localization_method": localization_method,
        "localization_basis": localization_basis,
        "localization_rigor": localization_rigor,
        "boundary_risk": boundary_risk,
        "boundary_method": boundary_method,
        "boundary_basis": boundary_basis,
        "boundary_rigor": boundary_rigor,
        "closure_lower_bound_evidence": closure_lower_bound_evidence,
        "closure_lower_bound_method": closure_lower_bound_method,
        "closure_lower_bound_basis": closure_lower_bound_basis,
        "closure_lower_bound_rigor": closure_lower_bound_rigor,
    }
