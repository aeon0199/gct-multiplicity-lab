from __future__ import annotations

from dataclasses import replace

from .models import Candidate, Partition
from .partitions import normalize_partition, shape_features


def _candidate_with_partition(
    candidate: Candidate,
    partition: Partition,
    *,
    generator_strategy: str,
    control_kind: str,
) -> Candidate:
    row_budget = max(len(partition) + 1, len(candidate.partition) + 1)
    features = shape_features(partition, row_budget=row_budget)
    features["padding_gap"] = float(candidate.search_slice.padding_gap)
    return replace(
        candidate,
        partition=partition,
        features=features,
        family=f"control::{candidate.family}",
        family_class=f"control::{control_kind}",
        generator_strategy=generator_strategy,
        candidate_role="control",
        control_kind=control_kind,
        lineage={
            "parent_candidate_id": candidate.candidate_id,
            "parent_family": candidate.family,
            "parent_partition": list(candidate.partition),
            "source": "control_bench",
            "control_kind": control_kind,
        },
    )


def _negative_first_row_drop_partition(partition: Partition) -> Partition | None:
    if not partition:
        return None
    transfer = max(1, partition[0] // 3)
    if partition[0] <= transfer:
        return None
    parts = list(partition)
    parts[0] -= transfer
    if len(parts) == 1:
        parts.append(transfer)
    else:
        parts[-1] += transfer
    candidate = normalize_partition(parts)
    return None if candidate == partition else candidate


def _synthetic_regularized_tail_partition(partition: Partition) -> Partition | None:
    if not partition:
        return None
    first_row = partition[0]
    tail_sum = sum(partition[1:])
    if tail_sum <= 0:
        return None
    tail_rows = max(2, len(partition) - 1)
    base, remainder = divmod(tail_sum, tail_rows)
    tail = [base + 1] * remainder + [base] * (tail_rows - remainder)
    candidate = normalize_partition([first_row] + tail)
    return None if candidate == partition else candidate


def build_control_bench(candidate: Candidate) -> list[Candidate]:
    controls: list[Candidate] = []
    negative_partition = _negative_first_row_drop_partition(candidate.partition)
    if negative_partition is not None:
        controls.append(
            _candidate_with_partition(
                candidate,
                negative_partition,
                generator_strategy="negative_first_row_drop_control_v1",
                control_kind="negative",
            )
        )

    synthetic_partition = _synthetic_regularized_tail_partition(candidate.partition)
    if synthetic_partition is not None:
        controls.append(
            _candidate_with_partition(
                candidate,
                synthetic_partition,
                generator_strategy="synthetic_regularized_tail_control_v1",
                control_kind="synthetic",
            )
        )

    deduped: list[Candidate] = []
    seen_ids: set[str] = set()
    for control in controls:
        if control.candidate_id in seen_ids:
            continue
        seen_ids.add(control.candidate_id)
        deduped.append(control)
    return deduped
