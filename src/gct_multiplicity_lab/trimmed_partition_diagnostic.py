from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .experiment_io import hash_payload, save_json_atomic, save_text_atomic
from .partitions import normalize_partition
from .witness_modes import effective_degree, padding_shift


@dataclass(frozen=True)
class TrimmedDiagnosticRow:
    source: str
    label: str
    regime: str
    classification: str
    n: int
    N: int
    degree: int
    codimension: int
    base_partition: tuple[int, ...]
    core_signature: tuple[int, ...]
    core_weight: int
    lift_profile: tuple[int, ...]
    lift_weight: int
    k: int
    raw_partition: tuple[int, ...]
    effective_degree: int
    padding_shift: int
    trimmed_partition: tuple[int, ...]
    trimmed_valid: bool
    destretched_trimmed_partition: tuple[int, ...] | None
    determinant_mass: int | None
    permanent_mass: int | None
    ratio: float | None


def _latest_json(root: Path, pattern: str) -> Path:
    matches = sorted((root / "data").glob(pattern))
    if not matches:
        raise FileNotFoundError(f"No diagnostic artifact found for pattern: {pattern}")
    return matches[-1]


def _classify_ratio_points(points_by_k: dict[int, dict[str, Any]]) -> str:
    point1 = points_by_k.get(1)
    point2 = points_by_k.get(2)
    point3 = points_by_k.get(3)
    if point2 is None:
        return "outside_pocket"
    det2 = point2.get("determinant_mass")
    perm2 = point2.get("permanent_mass")
    witness1 = bool(point1 and point1.get("witness_present"))
    witness2 = bool(point2.get("witness_present"))
    witness3 = bool(point3 and point3.get("witness_present"))
    if witness1 and not witness2:
        return "mirage_killed_by_stretch"
    if witness2 and det2 == 0 and perm2 not in (None, 0):
        det3 = None if point3 is None else point3.get("determinant_mass")
        perm3 = None if point3 is None else point3.get("permanent_mass")
        if point3 is None or (det3 == 0 and perm3 not in (None, 0)):
            return "type_a_clean_gap"
    if witness2 and det2 not in (None, 0) and perm2 not in (None, 0):
        return "type_b_ratio_advantage"
    return "outside_pocket"


def _trimmed_row(
    *,
    source: str,
    label: str,
    regime: str,
    classification: str,
    n: int,
    N: int,
    degree: int,
    base_partition: tuple[int, ...],
    k: int,
    raw_partition: tuple[int, ...],
    determinant_mass_value: int | None,
    permanent_mass_value: int | None,
    ratio_value: float | None,
    witness_mode: str = "ratio_growth",
) -> TrimmedDiagnosticRow:
    effective = effective_degree(witness_mode, degree=degree, stretch_factor=k)
    shift = padding_shift(witness_mode, degree=degree, n=n, N=N, stretch_factor=k)
    trimmed_first = raw_partition[0] - shift if raw_partition else -1
    trimmed = normalize_partition([trimmed_first, *raw_partition[1:]])
    trimmed_valid = trimmed_first >= 0 and sum(trimmed) == effective * n
    destretched = None
    if k > 0 and trimmed and all(value % k == 0 for value in trimmed):
        destretched = tuple(value // k for value in trimmed)
    core_signature = destretched or trimmed
    padded_core = list(core_signature) + [0] * max(0, len(base_partition) - len(core_signature))
    padded_base = list(base_partition) + [0] * max(0, len(core_signature) - len(base_partition))
    lift_profile = tuple(
        max(0, int(base_value) - int(core_value))
        for base_value, core_value in zip(padded_base, padded_core, strict=True)
    )
    return TrimmedDiagnosticRow(
        source=source,
        label=label,
        regime=regime,
        classification=classification,
        n=n,
        N=N,
        degree=degree,
        codimension=max(0, N - n),
        base_partition=base_partition,
        core_signature=core_signature,
        core_weight=sum(core_signature),
        lift_profile=lift_profile,
        lift_weight=sum(lift_profile),
        k=k,
        raw_partition=raw_partition,
        effective_degree=effective,
        padding_shift=shift,
        trimmed_partition=trimmed,
        trimmed_valid=trimmed_valid,
        destretched_trimmed_partition=destretched,
        determinant_mass=determinant_mass_value,
        permanent_mass=permanent_mass_value,
        ratio=ratio_value,
    )


def _rows_from_ratio_anchor(path: Path) -> list[TrimmedDiagnosticRow]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    points = payload["points"]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for point in points:
        grouped.setdefault(str(point["label"]), []).append(point)

    rows: list[TrimmedDiagnosticRow] = []
    for label, bucket in sorted(grouped.items()):
        points_by_k = {int(point["k"]): point for point in bucket}
        classification = _classify_ratio_points(points_by_k)
        regime = f"n{bucket[0]['n']}_N{bucket[0]['N']}_d{bucket[0]['degree']}"
        base_partition = tuple(int(value) for value in bucket[0]["partition"]) if 1 in points_by_k else tuple(
            int(value) for value in bucket[0]["partition"]
        )
        if 1 in points_by_k:
            base_partition = tuple(int(value) for value in points_by_k[1]["partition"])
        for k, point in sorted(points_by_k.items()):
            rows.append(
                _trimmed_row(
                    source="ratio_anchor_study",
                    label=label,
                    regime=regime,
                    classification=classification,
                    n=int(point["n"]),
                    N=int(point["N"]),
                    degree=int(point["degree"]),
                    base_partition=base_partition,
                    k=k,
                    raw_partition=tuple(int(value) for value in point["partition"]),
                    determinant_mass_value=(
                        None if point["determinant_mass"] is None else int(point["determinant_mass"])
                    ),
                    permanent_mass_value=(
                        None if point["permanent_mass"] is None else int(point["permanent_mass"])
                    ),
                    ratio_value=None if point["ratio"] is None else float(point["ratio"]),
                )
            )
    return rows


def _rows_from_pocket_map(path: Path) -> list[TrimmedDiagnosticRow]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    summary_rows = payload["summary"]
    rows: list[TrimmedDiagnosticRow] = []
    for summary in summary_rows:
        regime = f"n{summary['n']}_N{summary['N']}_d{summary['degree']}"
        classification = str(summary.get("signal_type") or summary.get("pocket_class") or "unknown")
        base_partition = tuple(int(value) for value in summary["base_partition"])
        for k in (1, 2, 3):
            ratio_key = f"ratio_k{k}"
            if ratio_key not in summary:
                continue
            if summary[ratio_key] is None and summary.get(f"det_k{k}") is None and summary.get(f"perm_k{k}") is None:
                continue
            rows.append(
                _trimmed_row(
                    source="pocket_map",
                    label=f"{regime}_{base_partition}",
                    regime=regime,
                    classification=classification,
                    n=int(summary["n"]),
                    N=int(summary["N"]),
                    degree=int(summary["degree"]),
                    base_partition=base_partition,
                    k=k,
                    raw_partition=tuple(value * k for value in base_partition),
                    determinant_mass_value=None if summary.get(f"det_k{k}") is None else int(summary[f"det_k{k}"]),
                    permanent_mass_value=None if summary.get(f"perm_k{k}") is None else int(summary[f"perm_k{k}"]),
                    ratio_value=None if summary.get(ratio_key) is None else float(summary[ratio_key]),
                )
            )
    return rows


def _summary(rows: list[TrimmedDiagnosticRow]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str], list[TrimmedDiagnosticRow]] = {}
    for row in rows:
        grouped.setdefault((row.classification, row.regime), []).append(row)

    summary_rows: list[dict[str, object]] = []
    for (classification, regime), bucket in sorted(grouped.items()):
        front_door_rows = [row for row in bucket if row.k == 2]
        signatures = sorted(
            {
                row.destretched_trimmed_partition or row.trimmed_partition
                for row in front_door_rows
            }
        )
        summary_rows.append(
            {
                "classification": classification,
                "regime": regime,
                "front_door_count": len(front_door_rows),
                "front_door_signatures": signatures,
                "core_lift_codim": sorted(
                    {
                        (row.core_signature, row.lift_profile, row.codimension)
                        for row in front_door_rows
                    }
                ),
            }
        )
    return summary_rows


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


def run_trimmed_partition_diagnostic(root: Path) -> dict[str, object]:
    ratio_path = _latest_json(root, "ratio_anchor_study/*/ratio_anchor_study.json")
    pocket_path = _latest_json(root, "two_row_pocket_map/*/two_row_pocket_map.json")
    ratio_rows = _rows_from_ratio_anchor(ratio_path)
    pocket_rows = _rows_from_pocket_map(pocket_path)
    rows = sorted(
        ratio_rows + pocket_rows,
        key=lambda row: (row.classification, row.regime, row.base_partition, row.k),
    )
    summary_rows = _summary(rows)
    run_id = datetime.now(timezone.utc).strftime("trimmed-diagnostic-%Y%m%dT%H%M%S%fZ")
    artifact_root = root / "data" / "trimmed_partition_diagnostic" / run_id
    json_path = artifact_root / "trimmed_partition_diagnostic.json"
    report_path = root / "reports" / "trimmed_partition_diagnostic.md"
    payload = {
        "run_id": run_id,
        "ratio_source": str(ratio_path),
        "pocket_source": str(pocket_path),
        "summary": summary_rows,
        "rows": rows,
    }
    payload_hash = hash_payload(payload)
    save_json_atomic(json_path, {"study_hash": payload_hash, **payload})
    report_text = "\n".join(
        [
            "# Trimmed Partition Diagnostic",
            "",
            f"- Run ID: `{run_id}`",
            f"- Study hash: `{payload_hash}`",
            f"- Ratio source: `{ratio_path}`",
            f"- Pocket source: `{pocket_path}`",
            "",
            "## Signature Summary",
            "",
            _table(summary_rows),
            "",
            "## Detailed Rows",
            "",
            _table(
                [
                    {
                        "classification": row.classification,
                        "regime": row.regime,
                        "label": row.label,
                        "n": row.n,
                        "N": row.N,
                        "degree": row.degree,
                        "codimension": row.codimension,
                        "base_partition": row.base_partition,
                        "core_signature": row.core_signature,
                        "lift_profile": row.lift_profile,
                        "lift_weight": row.lift_weight,
                        "k": row.k,
                        "raw_partition": row.raw_partition,
                        "padding_shift": row.padding_shift,
                        "trimmed_partition": row.trimmed_partition,
                        "destretched_trimmed": row.destretched_trimmed_partition,
                        "det_mass": row.determinant_mass,
                        "perm_mass": row.permanent_mass,
                        "ratio": row.ratio,
                    }
                    for row in rows
                ]
            ),
            "",
        ]
    )
    save_text_atomic(report_path, report_text)
    return {
        "run_id": run_id,
        "study_hash": payload_hash,
        "report": str(report_path),
        "json": str(json_path),
        "summary": summary_rows,
    }
