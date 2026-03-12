from __future__ import annotations

from dataclasses import replace

from .backends.base import DeterminantBackend, PermanentBackend
from .det_side_filter import evaluate_det_side
from .hwv_closure_lab import analyze_hwv_orbit_closure
from .models import Candidate, CandidateEvaluation
from .partitions import shape_features, stretch_partition
from .perm_side_probe import evaluate_perm_side
from .rank_candidates import gap_score


def evaluate_stretch_ray(
    candidate: Candidate,
    stretch_factors: tuple[int, ...],
    det_backend: DeterminantBackend,
    perm_backend: PermanentBackend,
    row_budget: int,
) -> list[CandidateEvaluation]:
    evaluations: list[CandidateEvaluation] = []
    for factor in stretch_factors:
        stretched_partition = stretch_partition(candidate.partition, factor)
        stretched_features = shape_features(stretched_partition, row_budget=row_budget)
        stretched_features["padding_gap"] = float(candidate.search_slice.padding_gap)
        base_partition = candidate.base_partition or candidate.partition
        stretched_lineage = dict(candidate.lineage)
        stretched_lineage["stretch_factor"] = factor
        stretched_candidate = replace(
            candidate,
            partition=stretched_partition,
            features=stretched_features,
            stretch_factor=factor,
            base_partition=base_partition,
            lineage=stretched_lineage,
        )
        det_signal = evaluate_det_side(stretched_candidate, det_backend)
        perm_signal = evaluate_perm_side(stretched_candidate, perm_backend)
        hwv_analysis = analyze_hwv_orbit_closure(
            candidate=stretched_candidate,
            determinant=det_signal,
            permanent=perm_signal,
            det_backend=det_backend,
            perm_backend=perm_backend,
        )
        evaluations.append(
            CandidateEvaluation(
                candidate_id=candidate.candidate_id,
                stretch_factor=factor,
                stretched_partition=stretched_partition,
                determinant=det_signal,
                permanent=perm_signal,
                hwv=hwv_analysis,
                gap_score=gap_score(det_signal, perm_signal, witness_mode=stretched_candidate.witness_mode),
            )
        )
    return evaluations
