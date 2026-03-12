from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .det_side_filter import build_det_backend
from .experiment_io import hash_payload, save_json_atomic, save_text_atomic
from .models import Candidate, SearchSlice
from .perm_side_probe import build_perm_backend
from .witness_modes import determinant_mass, permanent_mass, trajectory_policy, witness_gap


@dataclass(frozen=True)
class RatioAnchorCandidateSpec:
    label: str
    bucket: str
    search_slice: SearchSlice
    base_partition: tuple[int, ...]
    notes: str = ""
    k_values: tuple[int, ...] = (1, 2, 3)


@dataclass(frozen=True)
class RatioAnchorPoint:
    label: str
    bucket: str
    n: int
    N: int
    degree: int
    k: int
    partition: tuple[int, ...]
    determinant_mass: int | None
    permanent_mass: int | None
    determinant_score: float
    permanent_score: float
    ratio: float | None
    witness_present: bool
    witness_label: str
    effective_degree: int | None
    padding_shift: int | None
    notes: str = ""


def _ratio_value(det_mass: int | None, perm_mass: int | None) -> float | None:
    if det_mass is None or perm_mass is None:
        return None
    return round((1.0 + perm_mass) / (1.0 + det_mass), 3)


def ratio_anchor_specs() -> tuple[RatioAnchorCandidateSpec, ...]:
    return (
        RatioAnchorCandidateSpec(
            label="anchor_6_4",
            bucket="anchor",
            search_slice=SearchSlice(n=3, N=5, degree=2),
            base_partition=(6, 4),
            notes="Primary anchor candidate from the original exact runs.",
        ),
        RatioAnchorCandidateSpec(
            label="neighbor_7_3",
            bucket="same_weight_neighbor",
            search_slice=SearchSlice(n=3, N=5, degree=2),
            base_partition=(7, 3),
            notes="Two-row same-weight neighbor of the anchor.",
            k_values=(1, 2, 3),
        ),
        RatioAnchorCandidateSpec(
            label="neighbor_5_5",
            bucket="same_weight_neighbor",
            search_slice=SearchSlice(n=3, N=5, degree=2),
            base_partition=(5, 5),
            notes="Balanced same-weight neighbor of the anchor.",
            k_values=(1, 2, 3),
        ),
        RatioAnchorCandidateSpec(
            label="neighbor_8_2",
            bucket="same_weight_neighbor",
            search_slice=SearchSlice(n=3, N=5, degree=2),
            base_partition=(8, 2),
            notes="Long-first-row same-weight neighbor of the anchor.",
            k_values=(1, 2),
        ),
        RatioAnchorCandidateSpec(
            label="neighbor_5_4_1",
            bucket="same_weight_neighbor",
            search_slice=SearchSlice(n=3, N=5, degree=2),
            base_partition=(5, 4, 1),
            notes="Three-row same-weight neighbor of the anchor.",
            k_values=(1, 2),
        ),
        RatioAnchorCandidateSpec(
            label="analog_n6_7_5",
            bucket="scaled_analog",
            search_slice=SearchSlice(n=3, N=6, degree=2),
            base_partition=(7, 5),
            notes="Larger ambient-N analog with a first-row/body ratio close to the anchor.",
            k_values=(1, 2),
        ),
        RatioAnchorCandidateSpec(
            label="benchmark_6_6",
            bucket="benchmark_control",
            search_slice=SearchSlice(n=3, N=6, degree=2),
            base_partition=(6, 6),
            notes="Current dead benchmark family from the exact small-regime search.",
            k_values=(1, 2),
        ),
        RatioAnchorCandidateSpec(
            label="benchmark_6_4_2",
            bucket="benchmark_control",
            search_slice=SearchSlice(n=3, N=6, degree=2),
            base_partition=(6, 4, 2),
            notes="Current dead benchmark family from the exact small-regime search.",
            k_values=(1, 2),
        ),
    )


def _build_candidate(spec: RatioAnchorCandidateSpec, k: int) -> Candidate:
    partition = tuple(value * k for value in spec.base_partition)
    return Candidate(
        search_slice=spec.search_slice,
        family=f"ratio-study::{spec.label}",
        partition=partition,
        features={},
        family_class=f"ratio-study::{spec.bucket}",
        generator_strategy="ratio_anchor_study_v1",
        candidate_role="target",
        witness_mode="ratio_growth",
        stretch_factor=k,
        base_partition=spec.base_partition,
        lineage={
            "source": "ratio_anchor_study",
            "study_bucket": spec.bucket,
            "study_label": spec.label,
            "witness_mode": "ratio_growth",
            "stretch_factor": k,
            "base_partition": list(spec.base_partition),
            "notes": spec.notes,
        },
    )


def _summarize(points: list[RatioAnchorPoint]) -> list[dict[str, object]]:
    grouped: dict[str, list[RatioAnchorPoint]] = {}
    for point in points:
        grouped.setdefault(point.label, []).append(point)

    summaries: list[dict[str, object]] = []
    for label, bucket_points in sorted(grouped.items()):
        ordered = sorted(bucket_points, key=lambda point: point.k)
        ratio_by_k = {point.k: point.ratio for point in ordered}
        witness_by_k = {point.k: point.witness_present for point in ordered}
        policy = trajectory_policy("ratio_growth", witness_by_k)
        ratios = [point.ratio for point in ordered if point.ratio is not None]
        k_first_success = next((point.k for point in ordered if point.witness_present), None)
        k_first_failure = policy["k_first_failure"]
        delta_12 = None
        delta_23 = None
        if ratio_by_k.get(1) is not None and ratio_by_k.get(2) is not None:
            delta_12 = round(float(ratio_by_k[2]) - float(ratio_by_k[1]), 3)
        if ratio_by_k.get(2) is not None and ratio_by_k.get(3) is not None:
            delta_23 = round(float(ratio_by_k[3]) - float(ratio_by_k[2]), 3)
        if delta_12 is None and delta_23 is None:
            trend = "insufficient_data"
        elif delta_23 is not None and delta_23 > 0:
            trend = "improving_at_k3"
        elif delta_23 is not None and delta_23 < 0:
            trend = "declining_at_k3"
        elif delta_12 is not None and delta_12 > 0:
            trend = "improving_at_k2"
        elif delta_12 is not None and delta_12 < 0:
            trend = "declining_at_k2"
        else:
            trend = "flat"
        summaries.append(
            {
                "label": label,
                "bucket": ordered[0].bucket,
                "base_partition": ordered[0].partition if ordered[0].k == 1 else tuple(
                    value for value in ordered[0].partition
                ),
                "n": ordered[0].n,
                "N": ordered[0].N,
                "degree": ordered[0].degree,
                "ratio_k1": ratio_by_k.get(1),
                "ratio_k2": ratio_by_k.get(2),
                "ratio_k3": ratio_by_k.get(3),
                "delta_1_to_2": delta_12,
                "delta_2_to_3": delta_23,
                "witness_present_k1": witness_by_k.get(1),
                "witness_present_k2": witness_by_k.get(2),
                "witness_present_k3": witness_by_k.get(3),
                "k_first_success": k_first_success,
                "k_first_failure": k_first_failure,
                "front_door_factor": policy["front_door_factor"],
                "emergence_at_front_door": policy["emergence_at_front_door"],
                "trajectory_status": policy["stretch_witness_status"],
                "mean_ratio": round(sum(ratios) / len(ratios), 3) if ratios else None,
                "trend": trend,
                "notes": ordered[0].notes,
            }
        )
    return summaries


def _bucket_comparison(summary_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: dict[str, list[dict[str, object]]] = {}
    for row in summary_rows:
        grouped.setdefault(str(row["bucket"]), []).append(row)

    comparisons: list[dict[str, object]] = []
    for bucket, rows in sorted(grouped.items()):
        k2_survivors = sum(1 for row in rows if row["witness_present_k2"])
        k3_survivors = sum(1 for row in rows if row["witness_present_k3"])
        ratios_k2 = [float(row["ratio_k2"]) for row in rows if row["ratio_k2"] is not None]
        ratios_k3 = [float(row["ratio_k3"]) for row in rows if row["ratio_k3"] is not None]
        comparisons.append(
            {
                "bucket": bucket,
                "candidate_count": len(rows),
                "k2_survivor_count": k2_survivors,
                "k3_survivor_count": k3_survivors,
                "mean_ratio_k2": round(sum(ratios_k2) / len(ratios_k2), 3) if ratios_k2 else None,
                "mean_ratio_k3": round(sum(ratios_k3) / len(ratios_k3), 3) if ratios_k3 else None,
            }
        )
    return comparisons


def _format_markdown(
    *,
    run_id: str,
    payload_hash: str,
    summary_rows: list[dict[str, object]],
    bucket_rows: list[dict[str, object]],
    point_rows: list[RatioAnchorPoint],
) -> str:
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

    point_dicts = [
        {
            "label": point.label,
            "bucket": point.bucket,
            "n": point.n,
            "N": point.N,
            "degree": point.degree,
            "k": point.k,
            "partition": point.partition,
            "det_mass": point.determinant_mass,
            "perm_mass": point.permanent_mass,
            "ratio": point.ratio,
            "witness_present": point.witness_present,
            "witness_label": point.witness_label,
            "effective_degree": point.effective_degree,
            "padding_shift": point.padding_shift,
        }
        for point in point_rows
    ]
    survivors_k2 = [row["label"] for row in summary_rows if row["witness_present_k2"]]
    survivors_k3 = [row["label"] for row in summary_rows if row["witness_present_k3"]]
    lines = [
        "# Ratio Anchor Study",
        "",
        f"- Run ID: `{run_id}`",
        f"- Study hash: `{payload_hash}`",
        f"- Witness mode: `ratio_growth`",
        f"- Anchor: `(6, 4)` in `n=3, N=5, d=2`",
        "",
        "## Key Findings",
        "",
        f"- `k=2` survivors: `{survivors_k2}`",
        f"- `k=3` survivors: `{survivors_k3}`",
        "",
        "## Candidate Summary",
        "",
        _table(summary_rows),
        "",
        "## Bucket Comparison",
        "",
        _table(bucket_rows),
        "",
        "## Raw Points",
        "",
        _table(point_dicts),
        "",
    ]
    return "\n".join(lines)


def run_ratio_anchor_study(
    *,
    root: Path,
    det_backend_name: str = "sage-exact",
    perm_backend_name: str = "sage-exact",
) -> dict[str, object]:
    now = datetime.now(timezone.utc)
    run_id = now.strftime("ratio-anchor-%Y%m%dT%H%M%S%fZ")
    artifact_root = root / "data" / "ratio_anchor_study" / run_id
    report_path = root / "reports" / "ratio_anchor_study.md"
    json_path = artifact_root / "ratio_anchor_study.json"

    det_backend = build_det_backend(det_backend_name)
    perm_backend = build_perm_backend(perm_backend_name)
    specs = ratio_anchor_specs()
    points: list[RatioAnchorPoint] = []
    for spec in specs:
        for k in spec.k_values:
            candidate = _build_candidate(spec, k)
            determinant = det_backend.evaluate(candidate)
            permanent = perm_backend.evaluate(candidate)
            gap = witness_gap("ratio_growth", determinant, permanent)
            points.append(
                RatioAnchorPoint(
                    label=spec.label,
                    bucket=spec.bucket,
                    n=spec.search_slice.n,
                    N=spec.search_slice.N,
                    degree=spec.search_slice.degree,
                    k=k,
                    partition=candidate.partition,
                    determinant_mass=determinant_mass(determinant),
                    permanent_mass=permanent_mass(permanent),
                    determinant_score=determinant.suppression_score,
                    permanent_score=permanent.positivity_score,
                    ratio=_ratio_value(determinant_mass(determinant), permanent_mass(permanent)),
                    witness_present=bool(gap["present"]),
                    witness_label=str(gap["label"]),
                    effective_degree=permanent.details.get("effective_degree"),
                    padding_shift=permanent.details.get("padding_shift"),
                    notes=spec.notes,
                )
            )

    summary_rows = _summarize(points)
    bucket_rows = _bucket_comparison(summary_rows)
    payload = {
        "run_id": run_id,
        "created_at": now.isoformat(),
        "det_backend": det_backend_name,
        "perm_backend": perm_backend_name,
        "witness_mode": "ratio_growth",
        "specs": specs,
        "summary": summary_rows,
        "bucket_comparison": bucket_rows,
        "points": points,
    }
    payload_hash = hash_payload(payload)
    save_json_atomic(json_path, {"study_hash": payload_hash, **payload})
    markdown = _format_markdown(
        run_id=run_id,
        payload_hash=payload_hash,
        summary_rows=summary_rows,
        bucket_rows=bucket_rows,
        point_rows=points,
    )
    save_text_atomic(report_path, markdown)
    return {
        "run_id": run_id,
        "study_hash": payload_hash,
        "report": str(report_path),
        "json": str(json_path),
        "summary": summary_rows,
        "bucket_comparison": bucket_rows,
    }
