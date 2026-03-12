from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .det_side_filter import build_det_backend
from .experiment_io import hash_payload, save_json_atomic, save_text_atomic
from .models import Candidate, SearchSlice
from .partitions import shape_features
from .perm_side_probe import build_perm_backend
from .witness_modes import determinant_mass, permanent_mass, trajectory_policy, witness_gap


@dataclass(frozen=True)
class PocketSliceSpec:
    label: str
    n: int
    N: int
    degree_values: tuple[int, ...]


@dataclass(frozen=True)
class PocketPoint:
    regime_label: str
    n: int
    N: int
    degree: int
    base_partition: tuple[int, ...]
    k: int
    partition: tuple[int, ...]
    determinant_mass: int | None
    permanent_mass: int | None
    ratio: float | None
    witness_present: bool
    witness_label: str


def default_pocket_workers() -> int:
    cpu_total = os.cpu_count() or 2
    return max(1, min(4, cpu_total // 2 if cpu_total > 1 else 1))


def default_pocket_slices() -> tuple[PocketSliceSpec, ...]:
    return (
        PocketSliceSpec(label="n3_N5", n=3, N=5, degree_values=(1, 2, 3)),
        PocketSliceSpec(label="n4_N6", n=4, N=6, degree_values=(1, 2)),
    )


def scoped_pocket_slices(
    *,
    n: int | None = None,
    N: int | None = None,
    degrees: tuple[int, ...] | None = None,
) -> tuple[PocketSliceSpec, ...]:
    if n is None and N is None and degrees is None:
        return default_pocket_slices()
    if n is None or N is None:
        raise ValueError("Scoped pocket slices require both n and N.")
    degree_values = degrees or (1,)
    label = f"n{n}_N{N}"
    return (PocketSliceSpec(label=label, n=n, N=N, degree_values=degree_values),)


def two_row_partitions(weight: int) -> tuple[tuple[int, int], ...]:
    rows: list[tuple[int, int]] = []
    for second in range(1, (weight // 2) + 1):
        first = weight - second
        if first < second:
            continue
        rows.append((first, second))
    return tuple(rows)


def _ratio_value(det_mass: int | None, perm_mass: int | None) -> float | None:
    if det_mass is None or perm_mass is None:
        return None
    return round((1.0 + perm_mass) / (1.0 + det_mass), 3)


def _build_candidate(search_slice: SearchSlice, partition: tuple[int, ...], k: int) -> Candidate:
    base_partition = tuple(int(value // max(1, k)) for value in partition)
    features = shape_features(partition, row_budget=len(partition) + 1)
    features["padding_gap"] = float(search_slice.padding_gap)
    return Candidate(
        search_slice=search_slice,
        family="two_row_pocket_map",
        partition=partition,
        features=features,
        family_class="target::two_row_pocket_map",
        generator_strategy="two_row_pocket_map_v1",
        candidate_role="target",
        witness_mode="ratio_growth",
        stretch_factor=k,
        base_partition=base_partition,
        lineage={
            "source": "two_row_pocket_map",
            "witness_mode": "ratio_growth",
            "stretch_factor": k,
            "base_partition": list(base_partition),
        },
    )


def _point_rows(
    *,
    det_backend_name: str,
    perm_backend_name: str,
    slice_specs: tuple[PocketSliceSpec, ...],
    max_workers: int | None = None,
    progress_callback: Callable[[str], None] | None = None,
    partition_callback: Callable[[list[PocketPoint]], None] | None = None,
) -> list[PocketPoint]:
    det_backend = build_det_backend(det_backend_name)
    perm_backend = build_perm_backend(perm_backend_name)
    points: list[PocketPoint] = []
    tasks: list[tuple[PocketSliceSpec, int, tuple[int, int]]] = []
    for slice_spec in slice_specs:
        for degree in slice_spec.degree_values:
            search_slice = SearchSlice(n=slice_spec.n, N=slice_spec.N, degree=degree)
            for base_partition in two_row_partitions(search_slice.weight):
                tasks.append((slice_spec, degree, base_partition))

    def _evaluate_base_partition(
        slice_spec: PocketSliceSpec,
        degree: int,
        base_partition: tuple[int, int],
    ) -> list[PocketPoint]:
        search_slice = SearchSlice(n=slice_spec.n, N=slice_spec.N, degree=degree)
        local_points: list[PocketPoint] = []
        for k in (1, 2):
            partition = tuple(value * k for value in base_partition)
            candidate = _build_candidate(search_slice, partition, k)
            determinant = det_backend.evaluate(candidate)
            permanent = perm_backend.evaluate(candidate)
            gap = witness_gap("ratio_growth", determinant, permanent)
            local_points.append(
                PocketPoint(
                    regime_label=slice_spec.label,
                    n=slice_spec.n,
                    N=slice_spec.N,
                    degree=degree,
                    base_partition=base_partition,
                    k=k,
                    partition=partition,
                    determinant_mass=determinant_mass(determinant),
                    permanent_mass=permanent_mass(permanent),
                    ratio=_ratio_value(determinant_mass(determinant), permanent_mass(permanent)),
                    witness_present=bool(gap["present"]),
                    witness_label=str(gap["label"]),
                )
            )
        if local_points[-1].witness_present:
            partition = tuple(value * 3 for value in base_partition)
            candidate = _build_candidate(search_slice, partition, 3)
            determinant = det_backend.evaluate(candidate)
            permanent = perm_backend.evaluate(candidate)
            gap = witness_gap("ratio_growth", determinant, permanent)
            local_points.append(
                PocketPoint(
                    regime_label=slice_spec.label,
                    n=slice_spec.n,
                    N=slice_spec.N,
                    degree=degree,
                    base_partition=base_partition,
                    k=3,
                    partition=partition,
                    determinant_mass=determinant_mass(determinant),
                    permanent_mass=permanent_mass(permanent),
                    ratio=_ratio_value(determinant_mass(determinant), permanent_mass(permanent)),
                    witness_present=bool(gap["present"]),
                    witness_label=str(gap["label"]),
                )
            )
        return local_points

    worker_count = max_workers or default_pocket_workers()
    if progress_callback:
        progress_callback(
            f"Starting pocket map with {len(tasks)} base partitions and {worker_count} workers."
        )
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_map = {
            executor.submit(_evaluate_base_partition, slice_spec, degree, base_partition): (
                slice_spec,
                degree,
                base_partition,
            )
            for slice_spec, degree, base_partition in tasks
        }
        completed_count = 0
        for future in as_completed(future_map):
            slice_spec, degree, base_partition = future_map[future]
            local_points = future.result()
            points.extend(local_points)
            completed_count += 1
            if progress_callback:
                ordered = sorted(local_points, key=lambda point: point.k)
                ratios = ", ".join(
                    f"k={point.k}:ratio={point.ratio}" for point in ordered
                )
                progress_callback(
                    f"Completed {slice_spec.label} degree={degree} partition={base_partition} "
                    f"({completed_count}/{len(tasks)}). {ratios}"
                )
            if partition_callback:
                partition_callback(list(points))
    points.sort(key=lambda point: (point.regime_label, point.n, point.N, point.degree, point.base_partition, point.k))
    return points


def _classify(summary_row: dict[str, object]) -> str:
    k1 = bool(summary_row["witness_present_k1"])
    k2 = bool(summary_row["witness_present_k2"])
    k3 = summary_row["witness_present_k3"]
    if k1 and k2 and k3 is True:
        return "persistent_three_step"
    if (not k1) and k2 and k3 is True:
        return "emergence_persistent"
    if (not k1) and k2 and k3 is False:
        return "emergence_then_fade"
    if k1 and k2 and k3 is False:
        return "persistent_then_fade"
    if (not k2) and k1:
        return "lost_at_k2"
    if not k2:
        return "outside_pocket"
    return "k2_only"


def _signal_type(summary_row: dict[str, object]) -> str:
    if not bool(summary_row["witness_present_k2"]):
        return "outside_pocket"
    det_k2 = summary_row["det_k2"]
    det_k3 = summary_row["det_k3"]
    perm_k2 = summary_row["perm_k2"]
    perm_k3 = summary_row["perm_k3"]
    ratio_k2 = summary_row["ratio_k2"]
    if (
        det_k2 == 0
        and perm_k2 not in (None, 0)
        and (
            det_k3 is None
            or (det_k3 == 0 and perm_k3 not in (None, 0))
        )
    ):
        return "type_a_clean_gap"
    if (
        ratio_k2 is not None
        and float(ratio_k2) > 1.0
        and det_k2 not in (None, 0)
        and perm_k2 not in (None, 0)
    ):
        return "type_b_ratio_advantage"
    return "mixed_or_unclassified"


def _summaries(points: list[PocketPoint]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, int, int, int, tuple[int, ...]], list[PocketPoint]] = {}
    for point in points:
        key = (point.regime_label, point.n, point.N, point.degree, point.base_partition)
        grouped.setdefault(key, []).append(point)

    rows: list[dict[str, object]] = []
    for (regime_label, n, N, degree, base_partition), bucket in sorted(grouped.items()):
        ordered = sorted(bucket, key=lambda point: point.k)
        witness_by_k = {point.k: point.witness_present for point in ordered}
        ratio_by_k = {point.k: point.ratio for point in ordered}
        det_by_k = {point.k: point.determinant_mass for point in ordered}
        perm_by_k = {point.k: point.permanent_mass for point in ordered}
        policy = trajectory_policy("ratio_growth", witness_by_k)
        row = {
            "regime": regime_label,
            "n": n,
            "N": N,
            "degree": degree,
            "base_partition": base_partition,
            "ratio_k1": ratio_by_k.get(1),
            "ratio_k2": ratio_by_k.get(2),
            "ratio_k3": ratio_by_k.get(3),
            "det_k1": det_by_k.get(1),
            "det_k2": det_by_k.get(2),
            "det_k3": det_by_k.get(3),
            "perm_k1": perm_by_k.get(1),
            "perm_k2": perm_by_k.get(2),
            "perm_k3": perm_by_k.get(3),
            "witness_present_k1": policy["witness_present_k1"],
            "witness_present_k2": policy["witness_present_k2"],
            "witness_present_k3": policy["witness_present_k3"],
            "k_first_failure": policy["k_first_failure"],
            "front_door_factor": policy["front_door_factor"],
            "emergence_at_front_door": policy["emergence_at_front_door"],
            "trajectory_status": policy["stretch_witness_status"],
        }
        row["pocket_class"] = _classify(row)
        row["signal_type"] = _signal_type(row)
        rows.append(row)
    return rows


def _regime_comparison(summary_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, int, int, int], list[dict[str, object]]] = {}
    for row in summary_rows:
        key = (str(row["regime"]), int(row["n"]), int(row["N"]), int(row["degree"]))
        grouped.setdefault(key, []).append(row)

    comparisons: list[dict[str, object]] = []
    for (regime, n, N, degree), rows in sorted(grouped.items()):
        k2_survivors = [row for row in rows if row["witness_present_k2"]]
        k3_survivors = [row for row in rows if row["witness_present_k3"]]
        emergence_count = sum(1 for row in rows if row["emergence_at_front_door"])
        top_k2 = max(
            rows,
            key=lambda row: float(row["ratio_k2"]) if row["ratio_k2"] is not None else -1.0,
        )
        comparisons.append(
            {
                "regime": regime,
                "n": n,
                "N": N,
                "degree": degree,
                "candidate_count": len(rows),
                "k2_survivor_count": len(k2_survivors),
                "k3_survivor_count": len(k3_survivors),
                "emergence_count": emergence_count,
                "type_a_count": sum(1 for row in rows if row["signal_type"] == "type_a_clean_gap"),
                "type_b_count": sum(1 for row in rows if row["signal_type"] == "type_b_ratio_advantage"),
                "top_k2_partition": top_k2["base_partition"],
                "top_k2_ratio": top_k2["ratio_k2"],
            }
        )
    return comparisons


def _table(rows: list[dict[str, object]]) -> str:
    if not rows:
        return "_No rows._"
    headers = list(rows[0].keys())
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(header)) for header in headers) + " |")
    return "\n".join(lines)


def _markdown(
    *,
    run_id: str,
    payload_hash: str,
    summary_rows: list[dict[str, object]],
    regime_rows: list[dict[str, object]],
) -> str:
    live_pocket = [
        row["base_partition"]
        for row in summary_rows
        if row["regime"] == "n3_N5" and row["degree"] == 2 and row["witness_present_k2"]
    ]
    type_a_points = [
        row["base_partition"]
        for row in summary_rows
        if row["signal_type"] == "type_a_clean_gap"
    ]
    type_b_points = [
        row["base_partition"]
        for row in summary_rows
        if row["signal_type"] == "type_b_ratio_advantage"
    ]
    return "\n".join(
        [
            "# Two-Row Pocket Map",
            "",
            f"- Run ID: `{run_id}`",
            f"- Study hash: `{payload_hash}`",
            "- Witness mode: `ratio_growth`",
            "- Front door: `k = 2`",
            "",
            "## Key Findings",
            "",
            f"- Live `n=3, N=5, degree=2` two-row pocket: `{live_pocket}`",
            f"- Type A clean-gap points: `{type_a_points}`",
            f"- Type B ratio-advantage points: `{type_b_points}`",
            "",
            "## Regime Comparison",
            "",
            _table(regime_rows),
            "",
            "## Partition Summary",
            "",
            _table(summary_rows),
            "",
        ]
    )


def run_two_row_pocket_map(
    *,
    root: Path,
    det_backend_name: str = "sage-exact",
    perm_backend_name: str = "sage-exact",
    slice_specs: tuple[PocketSliceSpec, ...] | None = None,
    max_workers: int | None = None,
    progress_callback: Callable[[str], None] | None = None,
) -> dict[str, object]:
    now = datetime.now(timezone.utc)
    run_id = now.strftime("two-row-pocket-%Y%m%dT%H%M%S%fZ")
    artifact_root = root / "data" / "two_row_pocket_map" / run_id
    report_path = root / "reports" / "two_row_pocket_map.md"
    json_path = artifact_root / "two_row_pocket_map.json"
    partial_json_path = artifact_root / "two_row_pocket_map.partial.json"

    active_slice_specs = slice_specs or default_pocket_slices()
    active_workers = max_workers or default_pocket_workers()

    def _save_partial(current_points: list[PocketPoint]) -> None:
        summary_rows = _summaries(current_points)
        regime_rows = _regime_comparison(summary_rows)
        payload = {
            "run_id": run_id,
            "created_at": now.isoformat(),
            "det_backend": det_backend_name,
            "perm_backend": perm_backend_name,
            "witness_mode": "ratio_growth",
            "slice_specs": active_slice_specs,
            "max_workers": active_workers,
            "summary": summary_rows,
            "regime_comparison": regime_rows,
            "points": current_points,
            "status": "partial",
        }
        payload_hash = hash_payload(payload)
        save_json_atomic(partial_json_path, {"study_hash": payload_hash, **payload})
        save_text_atomic(
            report_path,
            _markdown(
                run_id=run_id,
                payload_hash=payload_hash,
                summary_rows=summary_rows,
                regime_rows=regime_rows,
            ),
        )

    points = _point_rows(
        det_backend_name=det_backend_name,
        perm_backend_name=perm_backend_name,
        slice_specs=active_slice_specs,
        max_workers=active_workers,
        progress_callback=progress_callback,
        partition_callback=_save_partial,
    )
    summary_rows = _summaries(points)
    regime_rows = _regime_comparison(summary_rows)
    payload = {
        "run_id": run_id,
        "created_at": now.isoformat(),
        "det_backend": det_backend_name,
        "perm_backend": perm_backend_name,
        "witness_mode": "ratio_growth",
        "slice_specs": active_slice_specs,
        "max_workers": active_workers,
        "summary": summary_rows,
        "regime_comparison": regime_rows,
        "points": points,
        "status": "finished",
    }
    payload_hash = hash_payload(payload)
    save_json_atomic(json_path, {"study_hash": payload_hash, **payload})
    save_text_atomic(
        report_path,
        _markdown(
            run_id=run_id,
            payload_hash=payload_hash,
            summary_rows=summary_rows,
            regime_rows=regime_rows,
        ),
    )
    return {
        "run_id": run_id,
        "study_hash": payload_hash,
        "report": str(report_path),
        "json": str(json_path),
        "summary": summary_rows,
        "regime_comparison": regime_rows,
    }
