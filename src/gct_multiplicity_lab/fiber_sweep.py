from __future__ import annotations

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
class FiberLift:
    label: str
    core_signature: tuple[int, ...]
    base_partition: tuple[int, ...]
    codimension: int
    lift_profile: tuple[int, ...]
    lift_weight: int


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


def _two_row_lifts(core_signature: tuple[int, ...], lift_weight: int) -> tuple[FiberLift, ...]:
    if len(core_signature) != 2:
        raise ValueError("Fiber sweep currently supports two-row cores only.")
    first, second = core_signature
    lifts: list[FiberLift] = []
    for top in range(lift_weight, -1, -1):
        bottom = lift_weight - top
        base_partition = normalize_partition([first + top, second + bottom])
        lift_profile = (top, bottom)
        lifts.append(
            FiberLift(
                label=f"lift_{top}_{bottom}",
                core_signature=core_signature,
                base_partition=base_partition,
                codimension=0,  # filled later
                lift_profile=lift_profile,
                lift_weight=lift_weight,
            )
        )
    return tuple(lifts)


def hook_fiber_lifts(*, n: int, N: int, degree: int) -> tuple[FiberLift, ...]:
    codimension = max(0, N - n)
    core_signature = (n * degree - 1, 1)
    lift_weight = degree * codimension
    return tuple(
        FiberLift(
            label=lift.label,
            core_signature=lift.core_signature,
            base_partition=lift.base_partition,
            codimension=codimension,
            lift_profile=lift.lift_profile,
            lift_weight=lift_weight,
        )
        for lift in _two_row_lifts(core_signature, lift_weight)
    )


def _candidate(search_slice: SearchSlice, partition: tuple[int, ...], base_partition: tuple[int, ...], k: int) -> Candidate:
    features = shape_features(partition, row_budget=len(partition) + 1)
    features["padding_gap"] = float(search_slice.padding_gap)
    return Candidate(
        search_slice=search_slice,
        family="fiber_sweep",
        partition=partition,
        features=features,
        family_class="prediction::fiber_sweep",
        generator_strategy="fiber_sweep_v1",
        candidate_role="target",
        witness_mode="ratio_growth",
        stretch_factor=k,
        base_partition=base_partition,
        lineage={
            "source": "fiber_sweep",
            "witness_mode": "ratio_growth",
            "stretch_factor": k,
            "base_partition": list(base_partition),
        },
    )


def run_fiber_sweep(
    *,
    root: Path,
    n: int,
    N: int,
    degree: int,
    det_backend_name: str = "sage-exact",
    perm_backend_name: str = "sage-exact",
    k_values: tuple[int, ...] = (1, 2),
    survivor_k_values: tuple[int, ...] = (3, 4, 5),
    progress_callback: Callable[[str], None] | None = None,
) -> dict[str, object]:
    now = datetime.now(timezone.utc)
    run_id = now.strftime("fiber-sweep-%Y%m%dT%H%M%S%fZ")
    artifact_root = root / "data" / "fiber_sweep" / run_id
    report_path = root / "reports" / "fiber_sweep.md"
    json_path = artifact_root / "fiber_sweep.json"
    partial_json_path = artifact_root / "fiber_sweep.partial.json"

    search_slice = SearchSlice(n=n, N=N, degree=degree)
    lifts = hook_fiber_lifts(n=n, N=N, degree=degree)
    det_backend = build_det_backend(det_backend_name)
    perm_backend = build_perm_backend(perm_backend_name)

    if len(k_values) < 2:
        raise ValueError("Fiber sweep requires at least k=1 and k=2 screening values.")

    screen_k_values = tuple(sorted(dict.fromkeys(k_values))[:2])
    promoted_k_values = tuple(
        dict.fromkeys(
            list(sorted(dict.fromkeys(k_values))[2:]) + list(dict.fromkeys(survivor_k_values))
        )
    )

    rows: list[dict[str, object]] = []

    def _lift_summaries_from_rows(current_rows: list[dict[str, object]]) -> list[dict[str, object]]:
        summaries: list[dict[str, object]] = []
        for lift in lifts:
            lift_rows = [row for row in current_rows if row["lift_label"] == lift.label]
            if not lift_rows:
                continue
            signal_type = _actual_signal_type(lift_rows)
            by_k = {int(row["k"]): row for row in lift_rows}
            summary = {
                "lift_label": lift.label,
                "core_signature": lift.core_signature,
                "lift_profile": lift.lift_profile,
                "codimension": lift.codimension,
                "lift_weight": lift.lift_weight,
                "base_partition": lift.base_partition,
                "actual_signal_type": signal_type,
                "tested_k_values": sorted(by_k),
                "ratio_k1": None if 1 not in by_k else by_k[1]["ratio"],
                "ratio_k2": None if 2 not in by_k else by_k[2]["ratio"],
                "ratio_k3": None if 3 not in by_k else by_k[3]["ratio"],
                "ratio_k4": None if 4 not in by_k else by_k[4]["ratio"],
                "ratio_k5": None if 5 not in by_k else by_k[5]["ratio"],
            }
            summaries.append(summary)
        return summaries

    def _save_payload(*, current_rows: list[dict[str, object]], status: str, destination: Path) -> str:
        summaries = _lift_summaries_from_rows(current_rows)
        payload = {
            "run_id": run_id,
            "created_at": now.isoformat(),
            "n": n,
            "N": N,
            "degree": degree,
            "core_signature": (n * degree - 1, 1),
            "codimension": max(0, N - n),
            "lift_weight": degree * max(0, N - n),
            "screen_k_values": list(screen_k_values),
            "promoted_k_values": list(promoted_k_values),
            "lifts": lifts,
            "rows": current_rows,
            "lift_summaries": summaries,
            "status": status,
        }
        payload_hash = hash_payload(payload)
        save_json_atomic(destination, {"study_hash": payload_hash, **payload})
        report_text = "\n".join(
            [
                "# Fiber Sweep",
                "",
                f"- Run ID: `{run_id}`",
                f"- Study hash: `{payload_hash}`",
                f"- Regime: `n={n}, N={N}, degree={degree}`",
                f"- Core signature: `{(n * degree - 1, 1)}`",
                f"- Codimension: `{max(0, N - n)}`",
                f"- Lift weight: `{degree * max(0, N - n)}`",
                f"- Screen k values: `{list(screen_k_values)}`",
                f"- Promoted k values: `{list(promoted_k_values)}`",
                "",
                "## Lift Summary",
                "",
                "| lift_label | core_signature | lift_profile | codimension | base_partition | actual_signal_type | tested_k_values | ratio_k1 | ratio_k2 | ratio_k3 | ratio_k4 | ratio_k5 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
                *[
                    f"| {row['lift_label']} | {row['core_signature']} | {row['lift_profile']} | {row['codimension']} | {row['base_partition']} | {row['actual_signal_type']} | {row['tested_k_values']} | {row['ratio_k1']} | {row['ratio_k2']} | {row['ratio_k3']} | {row['ratio_k4']} | {row['ratio_k5']} |"
                    for row in summaries
                ],
                "",
                "## Per-k Rows",
                "",
                "| lift_label | base_partition | k | det_mass | perm_mass | ratio | witness_present |",
                "| --- | --- | --- | --- | --- | --- | --- |",
                *[
                    f"| {row['lift_label']} | {row['base_partition']} | {row['k']} | {row['det_mass']} | {row['perm_mass']} | {row['ratio']} | {row['witness_present']} |"
                    for row in current_rows
                ],
                "",
            ]
        )
        save_text_atomic(report_path, report_text)
        return payload_hash

    if progress_callback:
        progress_callback(
            f"Starting fiber sweep for n={n}, N={N}, degree={degree} with {len(lifts)} lifts."
        )

    lift_rows: dict[str, list[dict[str, object]]] = {lift.label: [] for lift in lifts}

    def _evaluate_point(lift: FiberLift, k: int) -> dict[str, object]:
        partition = tuple(value * k for value in lift.base_partition)
        candidate = _candidate(search_slice, partition, lift.base_partition, k)
        determinant = det_backend.evaluate(candidate)
        permanent = perm_backend.evaluate(candidate)
        gap = witness_gap("ratio_growth", determinant, permanent)
        return {
            "lift_label": lift.label,
            "core_signature": lift.core_signature,
            "lift_profile": lift.lift_profile,
            "codimension": lift.codimension,
            "base_partition": lift.base_partition,
            "k": k,
            "partition": partition,
            "det_mass": determinant_mass(determinant),
            "perm_mass": permanent_mass(permanent),
            "ratio": gap["value"],
            "witness_present": gap["present"],
            "witness_label": gap["label"],
        }

    for lift_index, lift in enumerate(lifts, start=1):
        for k in screen_k_values:
            row = _evaluate_point(lift, k)
            lift_rows[lift.label].append(row)
            rows.append(row)
            rows.sort(key=lambda current: (current["base_partition"], current["k"]))
            payload_hash = _save_payload(current_rows=rows, status="partial", destination=partial_json_path)
            if progress_callback:
                progress_callback(
                    f"Completed {lift.label} base={lift.base_partition} k={k}: "
                    f"det={row['det_mass']} perm={row['perm_mass']} ratio={row['ratio']} "
                    f"(partial study hash={payload_hash})"
                )

        signal_type = _actual_signal_type(lift_rows[lift.label])
        if progress_callback:
            progress_callback(
                f"Screened lift {lift.label} ({lift_index}/{len(lifts)}) base={lift.base_partition} "
                f"signal={signal_type}"
            )

    last_screen_k = screen_k_values[-1]
    survivors = [
        lift
        for lift in lifts
        if {int(row["k"]): row for row in lift_rows[lift.label]}.get(last_screen_k, {}).get("witness_present")
    ]
    if progress_callback:
        progress_callback(f"Promoting {len(survivors)} of {len(lifts)} lifts beyond k={last_screen_k}.")

    for survivor_index, lift in enumerate(survivors, start=1):
        for k in promoted_k_values:
            row = _evaluate_point(lift, k)
            lift_rows[lift.label].append(row)
            rows.append(row)
            rows.sort(key=lambda current: (current["base_partition"], current["k"]))
            payload_hash = _save_payload(current_rows=rows, status="partial", destination=partial_json_path)
            if progress_callback:
                progress_callback(
                    f"Completed promoted {lift.label} ({survivor_index}/{len(survivors)}) "
                    f"base={lift.base_partition} k={k}: det={row['det_mass']} "
                    f"perm={row['perm_mass']} ratio={row['ratio']} "
                    f"(partial study hash={payload_hash})"
                )
            if not row["witness_present"]:
                break

        signal_type = _actual_signal_type(lift_rows[lift.label])
        if progress_callback:
            progress_callback(
                f"Completed promoted lift {lift.label} ({survivor_index}/{len(survivors)}) "
                f"base={lift.base_partition} signal={signal_type}"
            )

    rows.sort(key=lambda current: (current["base_partition"], current["k"]))
    payload_hash = _save_payload(current_rows=rows, status="finished", destination=json_path)
    return {
        "run_id": run_id,
        "study_hash": payload_hash,
        "report": str(report_path),
        "json": str(json_path),
        "rows": rows,
        "lift_summaries": _lift_summaries_from_rows(rows),
    }
