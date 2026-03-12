from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .det_side_filter import build_det_backend
from .experiment_io import hash_payload, save_json_atomic, save_text_atomic
from .models import Candidate, SearchSlice
from .partitions import normalize_partition, shape_features
from .perm_side_probe import build_perm_backend
from .witness_modes import determinant_mass, permanent_mass, witness_gap


@dataclass(frozen=True)
class PredictionTarget:
    label: str
    predicted_class: str
    core_signature: tuple[int, ...]
    base_partition: tuple[int, ...]
    codimension: int
    lift_profile: tuple[int, ...]


def _actual_signal_type(rows: list[dict[str, object]]) -> str:
    by_k = {int(row["k"]): row for row in rows}
    row2 = by_k.get(2)
    row3 = by_k.get(3)
    if row2 is None or not bool(row2.get("witness_present")):
        return "outside_pocket"
    det2 = row2.get("det_mass")
    perm2 = row2.get("perm_mass")
    if det2 == 0 and perm2 not in (None, 0):
        if row3 is None:
            return "type_a_clean_gap"
        det3 = row3.get("det_mass")
        perm3 = row3.get("perm_mass")
        if det3 == 0 and perm3 not in (None, 0):
            return "type_a_clean_gap"
    if det2 not in (None, 0) and perm2 not in (None, 0) and float(row2.get("ratio") or 0.0) > 1.0:
        return "type_b_ratio_advantage"
    return "mixed_or_unclassified"


def prediction_targets(*, n: int, N: int, degree: int) -> tuple[PredictionTarget, ...]:
    core_weight = n * degree
    codimension = max(0, N - n)
    lift_weight = degree * codimension
    cores: list[tuple[str, str, tuple[int, ...]]] = [
        ("type_a_hook", "type_a_clean_gap", (core_weight - 1, 1)),
        ("type_b_near_hook", "type_b_ratio_advantage", (core_weight - 2, 2)),
    ]
    if core_weight % 2 == 0:
        balanced = (core_weight // 2, core_weight // 2)
        if balanced not in [core for _, _, core in cores]:
            cores.append(("type_b_balanced", "type_b_ratio_advantage", balanced))

    targets: list[PredictionTarget] = []
    for label, predicted_class, core in cores:
        base_partition = normalize_partition([core[0] + lift_weight, *core[1:]])
        padded_core = list(core) + [0] * max(0, len(base_partition) - len(core))
        padded_base = list(base_partition) + [0] * max(0, len(core) - len(base_partition))
        lift_profile = tuple(
            max(0, int(base_value) - int(core_value))
            for base_value, core_value in zip(padded_base, padded_core, strict=True)
        )
        targets.append(
            PredictionTarget(
                label=label,
                predicted_class=predicted_class,
                core_signature=core,
                base_partition=base_partition,
                codimension=codimension,
                lift_profile=lift_profile,
            )
        )
    return tuple(targets)


def _candidate(search_slice: SearchSlice, partition: tuple[int, ...], base_partition: tuple[int, ...], k: int) -> Candidate:
    features = shape_features(partition, row_budget=len(partition) + 1)
    features["padding_gap"] = float(search_slice.padding_gap)
    return Candidate(
        search_slice=search_slice,
        family="prediction_study",
        partition=partition,
        features=features,
        family_class="prediction::core_lift_codim",
        generator_strategy="prediction_study_v1",
        candidate_role="target",
        witness_mode="ratio_growth",
        stretch_factor=k,
        base_partition=base_partition,
        lineage={
            "source": "prediction_study",
            "witness_mode": "ratio_growth",
            "stretch_factor": k,
            "base_partition": list(base_partition),
        },
    )


def run_prediction_study(
    *,
    root: Path,
    n: int,
    N: int,
    degree: int,
    det_backend_name: str = "sage-exact",
    perm_backend_name: str = "sage-exact",
    max_workers: int | None = None,
    progress_callback: Callable[[str], None] | None = None,
) -> dict[str, object]:
    now = datetime.now(timezone.utc)
    run_id = now.strftime("prediction-study-%Y%m%dT%H%M%S%fZ")
    artifact_root = root / "data" / "prediction_study" / run_id
    report_path = root / "reports" / "prediction_study.md"
    json_path = artifact_root / "prediction_study.json"
    partial_json_path = artifact_root / "prediction_study.partial.json"

    targets = prediction_targets(n=n, N=N, degree=degree)
    search_slice = SearchSlice(n=n, N=N, degree=degree)

    def _evaluate_target(target: PredictionTarget) -> list[dict[str, object]]:
        det_backend = build_det_backend(det_backend_name)
        perm_backend = build_perm_backend(perm_backend_name)
        target_rows: list[dict[str, object]] = []
        for k in (1, 2, 3):
            partition = tuple(value * k for value in target.base_partition)
            candidate = _candidate(search_slice, partition, target.base_partition, k)
            determinant = det_backend.evaluate(candidate)
            permanent = perm_backend.evaluate(candidate)
            gap = witness_gap("ratio_growth", determinant, permanent)
            row = {
                "target_label": target.label,
                "predicted_class": target.predicted_class,
                "core_signature": target.core_signature,
                "lift_profile": target.lift_profile,
                "codimension": target.codimension,
                "base_partition": target.base_partition,
                "k": k,
                "partition": partition,
                "det_mass": determinant_mass(determinant),
                "perm_mass": permanent_mass(permanent),
                "ratio": gap["value"],
                "witness_present": gap["present"],
                "witness_label": gap["label"],
            }
            target_rows.append(row)
        return target_rows

    def _target_summaries_from_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
        target_summaries: list[dict[str, object]] = []
        for target in targets:
            target_rows = [row for row in rows if row["target_label"] == target.label]
            signal_type = _actual_signal_type(target_rows)
            k2_row = next((row for row in target_rows if row["k"] == 2), None)
            k3_row = next((row for row in target_rows if row["k"] == 3), None)
            target_summaries.append(
                {
                    "target_label": target.label,
                    "predicted_class": target.predicted_class,
                    "actual_signal_type": signal_type,
                    "core_signature": target.core_signature,
                    "lift_profile": target.lift_profile,
                    "codimension": target.codimension,
                    "base_partition": target.base_partition,
                    "ratio_k2": None if k2_row is None else k2_row["ratio"],
                    "ratio_k3": None if k3_row is None else k3_row["ratio"],
                }
            )
        return target_summaries

    def _save_payload(*, rows: list[dict[str, object]], status: str, destination: Path) -> str:
        target_summaries = _target_summaries_from_rows(rows)
        payload = {
            "run_id": run_id,
            "created_at": now.isoformat(),
            "n": n,
            "N": N,
            "degree": degree,
            "targets": targets,
            "rows": rows,
            "target_summaries": target_summaries,
            "status": status,
            "max_workers": active_workers,
        }
        payload_hash = hash_payload(payload)
        save_json_atomic(destination, {"study_hash": payload_hash, **payload})
        report_text = "\n".join(
            [
                "# Prediction Study",
                "",
                f"- Run ID: `{run_id}`",
                f"- Study hash: `{payload_hash}`",
                f"- Regime: `n={n}, N={N}, degree={degree}`",
                f"- Max workers: `{active_workers}`",
                "",
                "## Targets",
                "",
                "| label | predicted_class | core_signature | lift_profile | codimension | base_partition |",
                "| --- | --- | --- | --- | --- | --- |",
                *[
                    f"| {target.label} | {target.predicted_class} | {target.core_signature} | {target.lift_profile} | {target.codimension} | {target.base_partition} |"
                    for target in targets
                ],
                "",
                "## Results",
                "",
                "| target_label | predicted_class | actual_signal_type | core_signature | lift_profile | codimension | base_partition | ratio_k2 | ratio_k3 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
                *[
                    f"| {row['target_label']} | {row['predicted_class']} | {row['actual_signal_type']} | "
                    f"{row['core_signature']} | {row['lift_profile']} | {row['codimension']} | {row['base_partition']} | "
                    f"{row['ratio_k2']} | {row['ratio_k3']} |"
                    for row in target_summaries
                ],
                "",
                "## Per-k Rows",
                "",
                "| target_label | predicted_class | core_signature | base_partition | k | det_mass | perm_mass | ratio | witness_present |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
                *[
                    f"| {row['target_label']} | {row['predicted_class']} | {row['core_signature']} | {row['base_partition']} | {row['k']} | {row['det_mass']} | {row['perm_mass']} | {row['ratio']} | {row['witness_present']} |"
                    for row in rows
                ],
                "",
            ]
        )
        save_text_atomic(report_path, report_text)
        return payload_hash

    active_workers = max(1, min(max_workers or len(targets), len(targets)))
    rows: list[dict[str, object]] = []
    if progress_callback:
        progress_callback(
            f"Starting prediction study for n={n}, N={N}, degree={degree} with {len(targets)} targets and {active_workers} workers."
        )
    with ThreadPoolExecutor(max_workers=active_workers) as executor:
        future_map = {executor.submit(_evaluate_target, target): target for target in targets}
        for completed_count, future in enumerate(as_completed(future_map), start=1):
            target = future_map[future]
            target_rows = future.result()
            rows.extend(target_rows)
            rows.sort(key=lambda row: (row["target_label"], row["k"]))
            payload_hash = _save_payload(rows=rows, status="partial", destination=partial_json_path)
            if progress_callback:
                k2_row = next((row for row in target_rows if row["k"] == 2), None)
                k3_row = next((row for row in target_rows if row["k"] == 3), None)
                progress_callback(
                    f"Completed target {target.label} ({completed_count}/{len(targets)}). "
                    f"k2 ratio={None if k2_row is None else k2_row['ratio']}, "
                    f"k3 ratio={None if k3_row is None else k3_row['ratio']}, "
                    f"partial study hash={payload_hash}"
                )
    rows.sort(key=lambda row: (row["target_label"], row["k"]))

    payload_hash = _save_payload(rows=rows, status="finished", destination=json_path)
    target_summaries = _target_summaries_from_rows(rows)
    return {
        "run_id": run_id,
        "study_hash": payload_hash,
        "report": str(report_path),
        "json": str(json_path),
        "targets": [target.__dict__ for target in targets],
        "rows": rows,
        "target_summaries": target_summaries,
    }
