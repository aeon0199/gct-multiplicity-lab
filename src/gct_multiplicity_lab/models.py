from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

Partition = tuple[int, ...]


@dataclass(frozen=True)
class SearchSlice:
    n: int
    N: int
    degree: int

    @property
    def weight(self) -> int:
        return self.N * self.degree

    @property
    def padding_gap(self) -> int:
        return self.N - self.n


@dataclass(frozen=True)
class ScanConfig:
    scan_name: str
    n_values: tuple[int, ...]
    n_max_factor: int
    degree_values: tuple[int, ...]
    stretch_factors: tuple[int, ...]
    max_rows: int
    min_first_row_ratio: float
    families: tuple[str, ...]
    det_backend: str
    perm_backend: str
    database_path: Path
    markdown_report_path: Path
    plot_path: Path
    witness_mode: str = "legacy_partition_stretch"

    @classmethod
    def from_dict(cls, payload: dict[str, Any], root: Path) -> "ScanConfig":
        return cls(
            scan_name=str(payload["scan_name"]),
            n_values=tuple(int(value) for value in payload["n_values"]),
            n_max_factor=int(payload["n_max_factor"]),
            degree_values=tuple(int(value) for value in payload["degree_values"]),
            stretch_factors=tuple(int(value) for value in payload["stretch_factors"]),
            max_rows=int(payload["max_rows"]),
            min_first_row_ratio=float(payload["min_first_row_ratio"]),
            families=tuple(str(name) for name in payload["families"]),
            det_backend=str(payload["det_backend"]),
            perm_backend=str(payload["perm_backend"]),
            witness_mode=str(payload.get("witness_mode", "legacy_partition_stretch")),
            database_path=root / str(payload["database_path"]),
            markdown_report_path=root / str(payload["markdown_report_path"]),
            plot_path=root / str(payload["plot_path"]),
        )


@dataclass(frozen=True)
class Candidate:
    search_slice: SearchSlice
    family: str
    partition: Partition
    features: dict[str, float]
    family_params: dict[str, int] = field(default_factory=dict)
    family_class: str = "primary_search_family"
    generator_strategy: str = "structured_partition_v1"
    candidate_role: str = "target"
    control_kind: str | None = None
    witness_mode: str = "legacy_partition_stretch"
    stretch_factor: int = 1
    base_partition: Partition | None = None
    lineage: dict[str, Any] = field(default_factory=dict)

    @property
    def candidate_id(self) -> str:
        partition_text = "_".join(str(value) for value in self.partition)
        base = (
            f"n{self.search_slice.n}-N{self.search_slice.N}-d{self.search_slice.degree}"
            f"-{partition_text}"
        )
        if self.candidate_role == "target" and self.control_kind is None:
            return base
        role_suffix = self.candidate_role
        if self.control_kind is not None:
            role_suffix += f"-{self.control_kind}"
        return f"{base}-{role_suffix}"


@dataclass(frozen=True)
class DeterminantSignal:
    backend: str
    exact: bool
    suppression_score: float
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PermanentSignal:
    backend: str
    exact: bool
    positivity_score: float
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CandidateEvaluation:
    candidate_id: str
    stretch_factor: int
    stretched_partition: Partition
    determinant: DeterminantSignal
    permanent: PermanentSignal
    hwv: "HWVAnalysis"
    gap_score: float


@dataclass(frozen=True)
class CandidateRanking:
    candidate_id: str
    witness_mode: str
    rank_score: float
    stretch_rank_score: float
    coefficient_rank_score: float
    orbit_rank_score: float
    mean_gap: float
    min_gap: float
    monotone_ratio: float
    evaluations: tuple[CandidateEvaluation, ...]
    witness_present_k1: bool | None = None
    witness_present_k2: bool | None = None
    witness_present_k3: bool | None = None
    k_first_failure: int | None = None
    degradation_slope: float = 0.0
    failure_cause_summary: str = "uncomputed"
    orbit_gap_peak: float = 0.0
    orbit_gap_status: str = "uncomputed"
    closure_status_summary: str = "uncomputed"
    localization_status_summary: str = "unknown"
    boundary_risk_summary: str = "unknown"
    closure_lower_bound_evidence_summary: str = "none"


@dataclass(frozen=True)
class HWVAnalysis:
    highest_weight: Partition
    generator: str
    witness_mode: str
    witness_present: bool
    witness_gap_value: float
    witness_gap_label: str
    witness_gap_basis: str
    shape_metrics: dict[str, Any]
    determinant_orbit_multiplicity: int | None
    permanent_orbit_multiplicity: int | None
    determinant_orbit_status: str
    permanent_orbit_status: str
    orbit_gap_status: str
    orbit_gap_score: float
    closure_lower_bound: int | None
    closure_upper_bound: int | None
    closure_status: str
    orbit_hwv_nonvanishing: str
    determinant_orbit_suppression: str
    localization_status: str
    localization_method: str
    localization_basis: str
    localization_rigor: str
    boundary_risk: str
    boundary_method: str
    boundary_basis: str
    boundary_rigor: str
    closure_lower_bound_evidence: str
    closure_lower_bound_method: str
    closure_lower_bound_basis: str
    closure_lower_bound_rigor: str
    fundamental_invariant_status: str
    closure_subtests: tuple["ClosureSubtestResult", ...] = ()
    boundary_notes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ClosureSubtestResult:
    subtest_name: str
    candidate_family: str
    target_partition: Partition
    object_side: str
    result: str
    method: str
    basis: str
    rigor: str
    artifact_path: str | None = None
    notes: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ArenaProbeResult:
    candidate_id: str
    family: str
    family_class: str
    generator_strategy: str
    candidate_role: str
    control_kind: str | None
    stretch_factor: int
    target_partition: Partition
    probe_name: str
    result: str
    robustness_score: float
    method: str
    basis: str
    rigor: str
    artifact_path: str | None = None
    notes: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ArenaFamilyProfile:
    candidate_id: str
    family: str
    family_class: str
    generator_strategy: str
    candidate_role: str
    control_kind: str | None
    base_partition: Partition
    first_row_robustness: float | None
    body_robustness: float | None
    stretch_robustness: float
    survival_vector: tuple[float | None, float | None, float]
    witness_trajectory: tuple[bool, ...]
    stretch_witness_status: str
    probe_failure_status: str
    passed_stretch_gate: bool
    k_first_failure: int | None
    failure_cause: str
    degradation_slope: float
    probe_survival_fraction: float | None
    cross_probe_agreement: float | None
    failure_signature: str
    arena_class: str
    decision_hint: str
    lineage: dict[str, Any] = field(default_factory=dict)
    autopsy_path: str | None = None
    summary: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ArenaEvent:
    event_index: int
    candidate_id: str
    family: str
    family_class: str
    generator_strategy: str
    candidate_role: str
    control_kind: str | None
    stretch_factor: int | None
    event_type: str
    event_stage: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProbeCalibrationRecord:
    probe_name: str
    target_probe_count: int
    negative_control_probe_count: int
    synthetic_control_probe_count: int
    target_kill_fraction: float | None
    negative_control_kill_fraction: float | None
    synthetic_control_survival_fraction: float | None
    target_mean_score: float | None
    negative_control_mean_score: float | None
    synthetic_control_mean_score: float | None
    mean_tested_neighbors: float | None
    calibration_status: str
    notes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ArenaRunArtifacts:
    profiles: tuple[ArenaFamilyProfile, ...]
    probe_results: tuple[ArenaProbeResult, ...]
    events: tuple[ArenaEvent, ...]
    calibrations: tuple[ProbeCalibrationRecord, ...]
    manifest: dict[str, Any] = field(default_factory=dict)
