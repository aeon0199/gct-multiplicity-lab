from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from .experiment_io import hash_payload, save_json_atomic, save_text_atomic
from .models import (
    ArenaEvent,
    ArenaFamilyProfile,
    ArenaProbeResult,
    Candidate,
    CandidateEvaluation,
    CandidateRanking,
    ClosureSubtestResult,
    ProbeCalibrationRecord,
    ScanConfig,
)
from .partitions import partition_text
from .rank_candidates import orbit_primary_score
from .witness_modes import witness_spec


class ResultStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(str(path))
        self._ensure_schema()

    def close(self) -> None:
        self.conn.close()

    def _ensure_schema(self) -> None:
        self.conn.execute(
            """
            create table if not exists runs (
                run_id varchar primary key,
                created_at timestamp,
                scan_name varchar,
                config_json varchar,
                config_hash varchar,
                manifest_path varchar,
                det_backend varchar,
                perm_backend varchar
            );
            """
        )
        self.conn.execute(
            """
            create table if not exists candidates (
                run_id varchar,
                candidate_id varchar,
                n_size integer,
                ambient_n integer,
                degree integer,
                weight integer,
                family varchar,
                family_class varchar,
                generator_strategy varchar,
                candidate_role varchar,
                control_kind varchar,
                partition_text varchar,
                partition_json varchar,
                features_json varchar,
                family_params_json varchar,
                lineage_json varchar
            );
            """
        )
        for statement in (
            "alter table runs add column if not exists config_hash varchar;",
            "alter table runs add column if not exists manifest_path varchar;",
            "alter table candidates add column if not exists family_class varchar;",
            "alter table candidates add column if not exists generator_strategy varchar;",
            "alter table candidates add column if not exists candidate_role varchar;",
            "alter table candidates add column if not exists control_kind varchar;",
            "alter table candidates add column if not exists lineage_json varchar;",
        ):
            self.conn.execute(statement)
        self.conn.execute(
            """
            create table if not exists evaluations (
                run_id varchar,
                candidate_id varchar,
                stretch_factor integer,
                stretched_partition_text varchar,
                stretched_partition_json varchar,
                det_score double,
                perm_score double,
                gap_score double,
                det_json varchar,
                perm_json varchar
            );
            """
        )
        self.conn.execute(
            """
            alter table evaluations add column if not exists hwv_json varchar;
            """
        )
        self.conn.execute(
            """
            create table if not exists closure_subtests (
                run_id varchar,
                candidate_id varchar,
                stretch_factor integer,
                subtest_name varchar,
                candidate_family varchar,
                target_partition_text varchar,
                target_partition_json varchar,
                object_side varchar,
                result varchar,
                method varchar,
                basis varchar,
                rigor varchar,
                artifact_path varchar,
                notes_json varchar,
                metrics_json varchar
            );
            """
        )
        self.conn.execute(
            """
            create table if not exists arena_runs (
                arena_run_id varchar primary key,
                created_at timestamp,
                source_run_id varchar,
                scan_name varchar,
                top_family_count integer,
                stretch_factors_json varchar,
                config_hash varchar,
                manifest_path varchar
            );
            """
        )
        self.conn.execute(
            """
            create table if not exists arena_probe_results (
                arena_run_id varchar,
                candidate_id varchar,
                family varchar,
                family_class varchar,
                generator_strategy varchar,
                candidate_role varchar,
                control_kind varchar,
                stretch_factor integer,
                target_partition_text varchar,
                target_partition_json varchar,
                probe_name varchar,
                result varchar,
                robustness_score double,
                method varchar,
                basis varchar,
                rigor varchar,
                artifact_path varchar,
                notes_json varchar,
                metrics_json varchar
            );
            """
        )
        self.conn.execute(
            """
            create table if not exists arena_profiles (
                arena_run_id varchar,
                candidate_id varchar,
                family varchar,
                family_class varchar,
                generator_strategy varchar,
                candidate_role varchar,
                control_kind varchar,
                base_partition_text varchar,
                base_partition_json varchar,
                first_row_robustness double,
                body_robustness double,
                stretch_robustness double,
                survival_vector_json varchar,
                witness_trajectory_json varchar,
                k_first_failure integer,
                failure_cause varchar,
                degradation_slope double,
                probe_survival_fraction double,
                cross_probe_agreement double,
                failure_signature varchar,
                arena_class varchar,
                decision_hint varchar,
                lineage_json varchar,
                autopsy_path varchar,
                summary_json varchar
            );
            """
        )
        self.conn.execute(
            """
            alter table arena_profiles add column if not exists stretch_witness_status varchar;
            """
        )
        self.conn.execute(
            """
            alter table arena_profiles add column if not exists probe_failure_status varchar;
            """
        )
        self.conn.execute(
            """
            alter table arena_profiles add column if not exists passed_stretch_gate boolean;
            """
        )
        self.conn.execute(
            """
            create table if not exists arena_events (
                arena_run_id varchar,
                event_index integer,
                candidate_id varchar,
                family varchar,
                family_class varchar,
                generator_strategy varchar,
                candidate_role varchar,
                control_kind varchar,
                stretch_factor integer,
                event_type varchar,
                event_stage varchar,
                payload_json varchar
            );
            """
        )
        self.conn.execute(
            """
            create table if not exists arena_probe_calibration (
                arena_run_id varchar,
                probe_name varchar,
                target_probe_count integer,
                negative_control_probe_count integer,
                synthetic_control_probe_count integer,
                target_kill_fraction double,
                negative_control_kill_fraction double,
                synthetic_control_survival_fraction double,
                target_mean_score double,
                negative_control_mean_score double,
                synthetic_control_mean_score double,
                mean_tested_neighbors double,
                calibration_status varchar,
                notes_json varchar
            );
            """
        )
        for statement in (
            "alter table arena_runs add column if not exists config_hash varchar;",
            "alter table arena_runs add column if not exists manifest_path varchar;",
            "alter table arena_probe_results add column if not exists family_class varchar;",
            "alter table arena_probe_results add column if not exists generator_strategy varchar;",
            "alter table arena_probe_results add column if not exists candidate_role varchar;",
            "alter table arena_probe_results add column if not exists control_kind varchar;",
            "alter table arena_profiles add column if not exists family_class varchar;",
            "alter table arena_profiles add column if not exists generator_strategy varchar;",
            "alter table arena_profiles add column if not exists candidate_role varchar;",
            "alter table arena_profiles add column if not exists control_kind varchar;",
            "alter table arena_profiles add column if not exists witness_trajectory_json varchar;",
            "alter table arena_profiles add column if not exists k_first_failure integer;",
            "alter table arena_profiles add column if not exists failure_cause varchar;",
            "alter table arena_profiles add column if not exists degradation_slope double;",
            "alter table arena_profiles add column if not exists probe_survival_fraction double;",
            "alter table arena_profiles add column if not exists cross_probe_agreement double;",
            "alter table arena_profiles add column if not exists lineage_json varchar;",
            "alter table arena_profiles add column if not exists autopsy_path varchar;",
        ):
            self.conn.execute(statement)
        self.conn.execute(
            """
            create table if not exists rankings (
                run_id varchar,
                candidate_id varchar,
                rank_score double,
                stretch_rank_score double,
                mean_gap double,
                min_gap double,
                monotone_ratio double
            );
            """
        )
        for statement in (
            "alter table rankings add column if not exists stretch_rank_score double;",
            "alter table rankings add column if not exists witness_present_k1 boolean;",
            "alter table rankings add column if not exists witness_present_k2 boolean;",
            "alter table rankings add column if not exists witness_present_k3 boolean;",
            "alter table rankings add column if not exists k_first_failure integer;",
            "alter table rankings add column if not exists degradation_slope double;",
            "alter table rankings add column if not exists failure_cause_summary varchar;",
        ):
            self.conn.execute(statement)
        self.conn.execute(
            """
            alter table rankings add column if not exists orbit_gap_peak double;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists orbit_gap_status varchar;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists closure_status_summary varchar;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists localization_status_summary varchar;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists boundary_risk_summary varchar;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists closure_lower_bound_evidence_summary varchar;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists coefficient_rank_score double;
            """
        )
        self.conn.execute(
            """
            alter table rankings add column if not exists orbit_rank_score double;
            """
        )

    def _artifact_root(self, run_id: str) -> Path:
        artifact_root = self.path.parent / "closure_subtests" / run_id
        artifact_root.mkdir(parents=True, exist_ok=True)
        return artifact_root

    def _arena_artifact_root(self, arena_run_id: str) -> Path:
        artifact_root = self.path.parent / "arena" / arena_run_id
        artifact_root.mkdir(parents=True, exist_ok=True)
        return artifact_root

    def _manifest_root(self) -> Path:
        manifest_root = self.path.parent / "manifests"
        manifest_root.mkdir(parents=True, exist_ok=True)
        return manifest_root

    def _persist_subtest_artifact(
        self,
        run_id: str,
        evaluation: CandidateEvaluation,
        subtest: ClosureSubtestResult,
    ) -> str:
        artifact_root = self._artifact_root(run_id)
        file_name = (
            f"{evaluation.candidate_id}-k{evaluation.stretch_factor}-{subtest.subtest_name}.json"
        )
        artifact_path = artifact_root / file_name
        payload = {
            "run_id": run_id,
            "candidate_id": evaluation.candidate_id,
            "stretch_factor": evaluation.stretch_factor,
            "subtest_name": subtest.subtest_name,
            "candidate_family": subtest.candidate_family,
            "target_partition": list(subtest.target_partition),
            "object_side": subtest.object_side,
            "result": subtest.result,
            "method": subtest.method,
            "basis": subtest.basis,
            "rigor": subtest.rigor,
            "notes": subtest.notes,
            "metrics": subtest.metrics,
        }
        save_json_atomic(artifact_path, payload)
        return str(artifact_path)

    def _store_closure_subtests(self, run_id: str, evaluation: CandidateEvaluation) -> list[dict[str, object]]:
        records: list[dict[str, object]] = []
        for subtest in evaluation.hwv.closure_subtests:
            artifact_path = self._persist_subtest_artifact(run_id, evaluation, subtest)
            record = {
                "subtest_name": subtest.subtest_name,
                "candidate_family": subtest.candidate_family,
                "target_partition": list(subtest.target_partition),
                "target_partition_text": partition_text(subtest.target_partition),
                "object_side": subtest.object_side,
                "result": subtest.result,
                "method": subtest.method,
                "basis": subtest.basis,
                "rigor": subtest.rigor,
                "artifact_path": artifact_path,
                "notes": subtest.notes,
                "metrics": subtest.metrics,
            }
            records.append(record)
            self.conn.execute(
                """
                insert into closure_subtests values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    evaluation.candidate_id,
                    evaluation.stretch_factor,
                    subtest.subtest_name,
                    subtest.candidate_family,
                    partition_text(subtest.target_partition),
                    json.dumps(subtest.target_partition),
                    subtest.object_side,
                    subtest.result,
                    subtest.method,
                    subtest.basis,
                    subtest.rigor,
                    artifact_path,
                    json.dumps(subtest.notes, sort_keys=True),
                    json.dumps(subtest.metrics, sort_keys=True),
                ],
            )
        return records

    def start_run(self, config: ScanConfig) -> str:
        now = datetime.now(timezone.utc)
        run_id = now.strftime("%Y%m%dT%H%M%S%fZ")
        config_payload = {
            "scan_name": config.scan_name,
            "n_values": list(config.n_values),
            "n_max_factor": config.n_max_factor,
            "degree_values": list(config.degree_values),
            "stretch_factors": list(config.stretch_factors),
            "max_rows": config.max_rows,
            "min_first_row_ratio": config.min_first_row_ratio,
            "families": list(config.families),
            "det_backend": config.det_backend,
            "perm_backend": config.perm_backend,
            "witness_mode": config.witness_mode,
        }
        config_json = json.dumps(config_payload, sort_keys=True)
        config_hash = hash_payload(config_payload)
        witness = witness_spec(config.witness_mode)
        manifest_path = self._manifest_root() / f"scan-{run_id}.json"
        save_json_atomic(
            manifest_path,
            {
                "run_id": run_id,
                "created_at": now.isoformat(),
                "config_hash": config_hash,
                "config": config_payload,
                "witness": {
                    "name": witness.name,
                    "stretch_semantics": witness.stretch_semantics,
                    "determinant_object": witness.determinant_object,
                    "permanent_object": witness.permanent_object,
                    "padding_semantics": witness.padding_semantics,
                    "gap_semantics": witness.gap_semantics,
                    "summary": witness.summary,
                },
                "database_path": str(self.path),
            },
        )
        self.conn.execute(
            """
            insert into runs (
                run_id,
                created_at,
                scan_name,
                config_json,
                config_hash,
                manifest_path,
                det_backend,
                perm_backend
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run_id,
                now,
                config.scan_name,
                config_json,
                config_hash,
                str(manifest_path),
                config.det_backend,
                config.perm_backend,
            ],
        )
        return run_id

    def start_arena_run(
        self,
        *,
        source_run_id: str,
        scan_name: str,
        top_family_count: int,
        stretch_factors: tuple[int, ...],
        manifest: dict[str, object] | None = None,
    ) -> str:
        now = datetime.now(timezone.utc)
        arena_run_id = now.strftime("arena-%Y%m%dT%H%M%S%fZ")
        payload = {
            "arena_run_id": arena_run_id,
            "created_at": now.isoformat(),
            "source_run_id": source_run_id,
            "scan_name": scan_name,
            "top_family_count": top_family_count,
            "stretch_factors": list(stretch_factors),
            "manifest": manifest or {},
        }
        config_hash = hash_payload(payload)
        manifest_path = self._manifest_root() / f"{arena_run_id}.json"
        save_json_atomic(manifest_path, {"config_hash": config_hash, **payload})
        self.conn.execute(
            """
            insert into arena_runs (
                arena_run_id,
                created_at,
                source_run_id,
                scan_name,
                top_family_count,
                stretch_factors_json,
                config_hash,
                manifest_path
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                arena_run_id,
                now,
                source_run_id,
                scan_name,
                top_family_count,
                json.dumps(list(stretch_factors)),
                config_hash,
                str(manifest_path),
            ],
        )
        return arena_run_id

    def store_candidate(self, run_id: str, candidate: Candidate) -> None:
        lineage = dict(candidate.lineage)
        lineage.setdefault("witness_mode", candidate.witness_mode)
        lineage.setdefault("stretch_factor", candidate.stretch_factor)
        lineage.setdefault("base_partition", list(candidate.base_partition or candidate.partition))
        self.conn.execute(
            """
            insert into candidates (
                run_id,
                candidate_id,
                n_size,
                ambient_n,
                degree,
                weight,
                family,
                family_class,
                generator_strategy,
                candidate_role,
                control_kind,
                partition_text,
                partition_json,
                features_json,
                family_params_json,
                lineage_json
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run_id,
                candidate.candidate_id,
                candidate.search_slice.n,
                candidate.search_slice.N,
                candidate.search_slice.degree,
                candidate.search_slice.weight,
                candidate.family,
                candidate.family_class,
                candidate.generator_strategy,
                candidate.candidate_role,
                candidate.control_kind,
                partition_text(candidate.partition),
                json.dumps(candidate.partition),
                json.dumps(candidate.features, sort_keys=True),
                json.dumps(candidate.family_params, sort_keys=True),
                json.dumps(lineage, sort_keys=True),
            ],
        )

    def load_candidate(self, run_id: str, candidate_id: str) -> Candidate:
        row = self.conn.execute(
            """
            select
                c.n_size,
                c.ambient_n,
                c.degree,
                c.family,
                c.family_class,
                c.generator_strategy,
                c.candidate_role,
                c.control_kind,
                c.partition_json,
                c.features_json,
                c.family_params_json,
                c.lineage_json
            from candidates c
            where c.run_id = ?
              and c.candidate_id = ?
            limit 1
            """,
            [run_id, candidate_id],
        ).fetchone()
        if row is None:
            raise KeyError(f"Candidate not found for run {run_id}: {candidate_id}")
        from .models import SearchSlice

        (
            n_size,
            ambient_n,
            degree,
            family,
            family_class,
            generator_strategy,
            candidate_role,
            control_kind,
            partition_json,
            features_json,
            family_params_json,
            lineage_json,
        ) = row
        lineage = dict(json.loads(lineage_json or "{}"))
        base_partition_values = lineage.get("base_partition", json.loads(partition_json))
        return Candidate(
            search_slice=SearchSlice(n=int(n_size), N=int(ambient_n), degree=int(degree)),
            family=str(family),
            family_class=str(family_class or family),
            generator_strategy=str(generator_strategy or "structured_partition_v1"),
            candidate_role=str(candidate_role or "target"),
            control_kind=None if control_kind is None else str(control_kind),
            partition=tuple(int(value) for value in json.loads(partition_json)),
            features=dict(json.loads(features_json)),
            family_params=dict(json.loads(family_params_json)),
            witness_mode=str(lineage.get("witness_mode", "legacy_partition_stretch")),
            stretch_factor=int(lineage.get("stretch_factor", 1)),
            base_partition=tuple(int(value) for value in base_partition_values),
            lineage=lineage,
        )

    def store_evaluation(self, run_id: str, evaluation: CandidateEvaluation) -> None:
        serialized_subtests = self._store_closure_subtests(run_id, evaluation)
        self.conn.execute(
            """
            insert into evaluations (
                run_id,
                candidate_id,
                stretch_factor,
                stretched_partition_text,
                stretched_partition_json,
                det_score,
                perm_score,
                gap_score,
                det_json,
                perm_json,
                hwv_json
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run_id,
                evaluation.candidate_id,
                evaluation.stretch_factor,
                partition_text(evaluation.stretched_partition),
                json.dumps(evaluation.stretched_partition),
                evaluation.determinant.suppression_score,
                evaluation.permanent.positivity_score,
                evaluation.gap_score,
                json.dumps(evaluation.determinant.details, sort_keys=True),
                json.dumps(evaluation.permanent.details, sort_keys=True),
                json.dumps(
                    {
                        "highest_weight": list(evaluation.hwv.highest_weight),
                        "generator": evaluation.hwv.generator,
                        "witness_mode": evaluation.hwv.witness_mode,
                        "witness_present": evaluation.hwv.witness_present,
                        "witness_gap_value": evaluation.hwv.witness_gap_value,
                        "witness_gap_label": evaluation.hwv.witness_gap_label,
                        "witness_gap_basis": evaluation.hwv.witness_gap_basis,
                        "shape_metrics": evaluation.hwv.shape_metrics,
                        "determinant_orbit_multiplicity": evaluation.hwv.determinant_orbit_multiplicity,
                        "permanent_orbit_multiplicity": evaluation.hwv.permanent_orbit_multiplicity,
                        "determinant_orbit_status": evaluation.hwv.determinant_orbit_status,
                        "permanent_orbit_status": evaluation.hwv.permanent_orbit_status,
                        "orbit_gap_status": evaluation.hwv.orbit_gap_status,
                        "orbit_gap_score": evaluation.hwv.orbit_gap_score,
                        "closure_lower_bound": evaluation.hwv.closure_lower_bound,
                        "closure_upper_bound": evaluation.hwv.closure_upper_bound,
                        "closure_status": evaluation.hwv.closure_status,
                        "orbit_hwv_nonvanishing": evaluation.hwv.orbit_hwv_nonvanishing,
                        "determinant_orbit_suppression": evaluation.hwv.determinant_orbit_suppression,
                        "localization_status": evaluation.hwv.localization_status,
                        "localization_method": evaluation.hwv.localization_method,
                        "localization_basis": evaluation.hwv.localization_basis,
                        "localization_rigor": evaluation.hwv.localization_rigor,
                        "boundary_risk": evaluation.hwv.boundary_risk,
                        "boundary_method": evaluation.hwv.boundary_method,
                        "boundary_basis": evaluation.hwv.boundary_basis,
                        "boundary_rigor": evaluation.hwv.boundary_rigor,
                        "closure_lower_bound_evidence": evaluation.hwv.closure_lower_bound_evidence,
                        "closure_lower_bound_method": evaluation.hwv.closure_lower_bound_method,
                        "closure_lower_bound_basis": evaluation.hwv.closure_lower_bound_basis,
                        "closure_lower_bound_rigor": evaluation.hwv.closure_lower_bound_rigor,
                        "fundamental_invariant_status": evaluation.hwv.fundamental_invariant_status,
                        "closure_subtests": serialized_subtests,
                        "boundary_notes": evaluation.hwv.boundary_notes,
                    },
                    sort_keys=True,
                ),
            ],
        )

    def store_ranking(self, run_id: str, ranking: CandidateRanking) -> None:
        self.conn.execute(
            """
            insert into rankings (
                run_id,
                candidate_id,
                rank_score,
                stretch_rank_score,
                coefficient_rank_score,
                orbit_rank_score,
                mean_gap,
                min_gap,
                monotone_ratio,
                witness_present_k1,
                witness_present_k2,
                witness_present_k3,
                k_first_failure,
                degradation_slope,
                failure_cause_summary,
                orbit_gap_peak,
                orbit_gap_status,
                closure_status_summary,
                localization_status_summary,
                boundary_risk_summary,
                closure_lower_bound_evidence_summary
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run_id,
                ranking.candidate_id,
                ranking.rank_score,
                ranking.stretch_rank_score,
                ranking.coefficient_rank_score,
                ranking.orbit_rank_score,
                ranking.mean_gap,
                ranking.min_gap,
                ranking.monotone_ratio,
                ranking.witness_present_k1,
                ranking.witness_present_k2,
                ranking.witness_present_k3,
                ranking.k_first_failure,
                ranking.degradation_slope,
                ranking.failure_cause_summary,
                ranking.orbit_gap_peak,
                ranking.orbit_gap_status,
                ranking.closure_status_summary,
                ranking.localization_status_summary,
                ranking.boundary_risk_summary,
                ranking.closure_lower_bound_evidence_summary,
            ],
        )

    def latest_run_id(self) -> str | None:
        row = self.conn.execute(
            """
            select run_id
            from runs
            order by created_at desc
            limit 1
            """
        ).fetchone()
        return None if row is None else str(row[0])

    def top_candidates(self, run_id: str, limit: int = 20):
        return self.conn.execute(
            """
            select
                r.run_id,
                r.candidate_id,
                c.family,
                c.family_class,
                c.generator_strategy,
                c.partition_text,
                c.n_size,
                c.ambient_n,
                c.degree,
                r.rank_score,
                r.stretch_rank_score,
                r.coefficient_rank_score,
                r.orbit_rank_score,
                r.mean_gap,
                r.min_gap,
                r.monotone_ratio,
                r.witness_present_k1,
                r.witness_present_k2,
                r.witness_present_k3,
                r.k_first_failure,
                r.degradation_slope,
                r.failure_cause_summary,
                r.orbit_gap_peak,
                r.orbit_gap_status,
                r.closure_status_summary,
                r.localization_status_summary,
                r.boundary_risk_summary,
                r.closure_lower_bound_evidence_summary
            from rankings r
            join candidates c
              on r.run_id = c.run_id
             and r.candidate_id = c.candidate_id
            where r.run_id = ?
            order by r.rank_score desc, r.stretch_rank_score desc, r.orbit_rank_score desc, r.mean_gap desc
            limit ?
            """,
            [run_id, limit],
        ).fetchdf()

    def benchmark_comparison_table(self, run_id: str) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                c.generator_strategy,
                c.family_class,
                count(*) as candidate_count,
                avg(r.rank_score) as mean_rank_score,
                avg(r.stretch_rank_score) as mean_stretch_rank_score,
                sum(case when coalesce(r.witness_present_k2, false) then 1 else 0 end) as k2_survivor_count,
                sum(case when coalesce(r.witness_present_k3, false) then 1 else 0 end) as k3_survivor_count,
                avg(coalesce(r.k_first_failure, 4)) as mean_first_failure_depth,
                avg(coalesce(r.degradation_slope, 0.0)) as mean_degradation_slope
            from rankings r
            join candidates c
              on r.run_id = c.run_id
             and r.candidate_id = c.candidate_id
            where r.run_id = ?
            group by c.generator_strategy, c.family_class
            order by mean_stretch_rank_score desc nulls last, mean_rank_score desc nulls last
            """
            ,
            [run_id],
        ).fetchdf()

    def latest_arena_run_id(self) -> str | None:
        row = self.conn.execute(
            """
            select arena_run_id
            from arena_runs
            order by created_at desc
            limit 1
            """
        ).fetchone()
        return None if row is None else str(row[0])

    def top_hwv_evaluations(self, run_id: str, limit: int = 20) -> pd.DataFrame:
        rows = self.conn.execute(
            """
            select
                c.candidate_id,
                c.family,
                e.stretch_factor,
                e.stretched_partition_text,
                e.gap_score,
                e.hwv_json
            from evaluations e
            join candidates c
              on e.run_id = c.run_id
             and e.candidate_id = c.candidate_id
            where e.run_id = ?
            """,
            [run_id],
        ).fetchall()
        records: list[dict[str, object]] = []
        for candidate_id, family, stretch_factor, partition_text_value, gap_score_value, hwv_json in rows:
            payload = json.loads(hwv_json) if hwv_json else {}
            orbit_rank_score = orbit_primary_score_from_payload(payload)
            records.append(
                {
                    "candidate_id": candidate_id,
                    "family": family,
                    "stretch_factor": stretch_factor,
                    "partition_text": partition_text_value,
                    "gap_score": gap_score_value,
                    "highest_weight": tuple(payload.get("highest_weight", [])),
                    "generator": payload.get("generator"),
                    "witness_mode": payload.get("witness_mode"),
                    "witness_present": payload.get("witness_present"),
                    "witness_gap_label": payload.get("witness_gap_label"),
                    "witness_gap_value": payload.get("witness_gap_value"),
                    "determinant_orbit_status": payload.get("determinant_orbit_status"),
                    "permanent_orbit_status": payload.get("permanent_orbit_status"),
                    "determinant_orbit_multiplicity": payload.get("determinant_orbit_multiplicity"),
                    "permanent_orbit_multiplicity": payload.get("permanent_orbit_multiplicity"),
                    "orbit_gap_status": payload.get("orbit_gap_status"),
                    "orbit_gap_score": payload.get("orbit_gap_score"),
                    "orbit_rank_score": orbit_rank_score,
                    "orbit_hwv_nonvanishing": payload.get("orbit_hwv_nonvanishing"),
                    "determinant_orbit_suppression": payload.get("determinant_orbit_suppression"),
                    "localization_status": payload.get("localization_status"),
                    "localization_method": payload.get("localization_method"),
                    "localization_rigor": payload.get("localization_rigor"),
                    "boundary_risk": payload.get("boundary_risk"),
                    "boundary_method": payload.get("boundary_method"),
                    "boundary_rigor": payload.get("boundary_rigor"),
                    "closure_lower_bound_evidence": payload.get("closure_lower_bound_evidence"),
                    "closure_lower_bound_method": payload.get("closure_lower_bound_method"),
                    "closure_lower_bound_rigor": payload.get("closure_lower_bound_rigor"),
                    "closure_status": payload.get("closure_status"),
                    "fundamental_invariant_status": payload.get("fundamental_invariant_status"),
                }
            )
        frame = pd.DataFrame.from_records(records)
        if frame.empty:
            return frame
        return frame.sort_values(
            by=["orbit_rank_score", "orbit_gap_score", "gap_score"],
            ascending=[False, False, False],
            ignore_index=True,
        ).head(limit)

    def top_closure_subtests(self, run_id: str, limit: int = 20) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                s.candidate_id,
                c.family,
                s.stretch_factor,
                s.subtest_name,
                s.target_partition_text,
                s.object_side,
                s.result,
                s.method,
                s.rigor,
                s.basis,
                s.artifact_path
            from closure_subtests s
            join candidates c
              on s.run_id = c.run_id
             and s.candidate_id = c.candidate_id
            left join rankings r
              on s.run_id = r.run_id
             and s.candidate_id = r.candidate_id
            where s.run_id = ?
            order by coalesce(r.rank_score, 0) desc, s.candidate_id asc, s.stretch_factor asc, s.subtest_name asc
            limit ?
            """,
            [run_id, limit],
        ).fetchdf()

    def store_arena_probe_results(
        self,
        arena_run_id: str,
        probe_results: list[ArenaProbeResult],
    ) -> None:
        for result in probe_results:
            artifact_path = self._arena_artifact_root(arena_run_id) / (
                f"{result.candidate_id}-k{result.stretch_factor}-{result.probe_name}.json"
            )
            artifact_payload = {
                "arena_run_id": arena_run_id,
                "candidate_id": result.candidate_id,
                "family": result.family,
                "family_class": result.family_class,
                "generator_strategy": result.generator_strategy,
                "candidate_role": result.candidate_role,
                "control_kind": result.control_kind,
                "stretch_factor": result.stretch_factor,
                "target_partition": list(result.target_partition),
                "probe_name": result.probe_name,
                "result": result.result,
                "robustness_score": result.robustness_score,
                "method": result.method,
                "basis": result.basis,
                "rigor": result.rigor,
                "notes": result.notes,
                "metrics": result.metrics,
            }
            save_json_atomic(artifact_path, artifact_payload)
            self.conn.execute(
                """
                insert into arena_probe_results (
                    arena_run_id,
                    candidate_id,
                    family,
                    family_class,
                    generator_strategy,
                    candidate_role,
                    control_kind,
                    stretch_factor,
                    target_partition_text,
                    target_partition_json,
                    probe_name,
                    result,
                    robustness_score,
                    method,
                    basis,
                    rigor,
                    artifact_path,
                    notes_json,
                    metrics_json
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    arena_run_id,
                    result.candidate_id,
                    result.family,
                    result.family_class,
                    result.generator_strategy,
                    result.candidate_role,
                    result.control_kind,
                    result.stretch_factor,
                    partition_text(result.target_partition),
                    json.dumps(result.target_partition),
                    result.probe_name,
                    result.result,
                    result.robustness_score,
                    result.method,
                    result.basis,
                    result.rigor,
                    str(artifact_path),
                    json.dumps(result.notes, sort_keys=True),
                    json.dumps(result.metrics, sort_keys=True),
                ],
            )

    def _write_autopsy(self, arena_run_id: str, profile: ArenaFamilyProfile) -> str:
        autopsy_path = self._arena_artifact_root(arena_run_id) / f"{profile.candidate_id}-autopsy.md"
        stretch_summary = profile.summary.get("stretch_summary", [])
        strongest_probe = "none"
        strongest_score = -1.0
        for item in stretch_summary:
            combined_score = float(item.get("combined_probe_score", -1.0))
            if combined_score > strongest_score:
                strongest_score = combined_score
                strongest_probe = (
                    f"k={item.get('stretch_factor')} / first_row={item.get('first_row_result', 'not_run')} "
                    f"/ body={item.get('body_result', 'not_run')}"
                )
        lines = [
            f"# Family Autopsy: {profile.candidate_id}",
            "",
            f"- Family: `{profile.family}`",
            f"- Family class: `{profile.family_class}`",
            f"- Role: `{profile.candidate_role}`",
            f"- Control kind: `{profile.control_kind or 'none'}`",
            f"- Generator strategy: `{profile.generator_strategy}`",
            f"- Witness mode: `{profile.lineage.get('witness_mode', 'legacy_partition_stretch')}`",
            f"- Base partition: `{partition_text(profile.base_partition)}`",
            f"- Stretch witness status: `{profile.stretch_witness_status}`",
            f"- Probe failure status: `{profile.probe_failure_status}`",
            f"- Failure signature: `{profile.failure_signature}`",
            f"- Failure cause: `{profile.failure_cause}`",
            f"- k first failure: `{profile.k_first_failure}`",
            f"- Witness trajectory: `{list(profile.witness_trajectory)}`",
            f"- Strongest surviving probe view: `{strongest_probe}`",
            f"- Decision hint: `{profile.decision_hint}`",
            "",
            "## Lineage",
            "",
            json.dumps(profile.lineage, indent=2, sort_keys=True),
            "",
            "## Summary",
            "",
            json.dumps(profile.summary, indent=2, sort_keys=True),
            "",
        ]
        save_text_atomic(autopsy_path, "\n".join(lines))
        return str(autopsy_path)

    def store_arena_profiles(
        self,
        arena_run_id: str,
        profiles: list[ArenaFamilyProfile],
    ) -> None:
        for profile in profiles:
            autopsy_path = self._write_autopsy(arena_run_id, profile)
            self.conn.execute(
                """
                insert into arena_profiles (
                    arena_run_id,
                    candidate_id,
                    family,
                    family_class,
                    generator_strategy,
                    candidate_role,
                    control_kind,
                    base_partition_text,
                    base_partition_json,
                    first_row_robustness,
                    body_robustness,
                    stretch_robustness,
                    survival_vector_json,
                    witness_trajectory_json,
                    k_first_failure,
                    failure_cause,
                    degradation_slope,
                    probe_survival_fraction,
                    cross_probe_agreement,
                    failure_signature,
                    arena_class,
                    decision_hint,
                    lineage_json,
                    autopsy_path,
                    summary_json,
                    stretch_witness_status,
                    probe_failure_status,
                    passed_stretch_gate
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    arena_run_id,
                    profile.candidate_id,
                    profile.family,
                    profile.family_class,
                    profile.generator_strategy,
                    profile.candidate_role,
                    profile.control_kind,
                    partition_text(profile.base_partition),
                    json.dumps(profile.base_partition),
                    profile.first_row_robustness,
                    profile.body_robustness,
                    profile.stretch_robustness,
                    json.dumps(list(profile.survival_vector)),
                    json.dumps(list(profile.witness_trajectory)),
                    profile.k_first_failure,
                    profile.failure_cause,
                    profile.degradation_slope,
                    profile.probe_survival_fraction,
                    profile.cross_probe_agreement,
                    profile.failure_signature,
                    profile.arena_class,
                    profile.decision_hint,
                    json.dumps(profile.lineage, sort_keys=True),
                    autopsy_path,
                    json.dumps(profile.summary, sort_keys=True),
                    profile.stretch_witness_status,
                    profile.probe_failure_status,
                    profile.passed_stretch_gate,
                ],
            )

    def store_arena_events(self, arena_run_id: str, events: list[ArenaEvent]) -> None:
        if not events:
            return
        artifact_path = self._arena_artifact_root(arena_run_id) / "events.json"
        save_json_atomic(
            artifact_path,
            [
                {
                    "event_index": event.event_index,
                    "candidate_id": event.candidate_id,
                    "family": event.family,
                    "family_class": event.family_class,
                    "generator_strategy": event.generator_strategy,
                    "candidate_role": event.candidate_role,
                    "control_kind": event.control_kind,
                    "stretch_factor": event.stretch_factor,
                    "event_type": event.event_type,
                    "event_stage": event.event_stage,
                    "payload": event.payload,
                }
                for event in events
            ],
        )
        for event in events:
            self.conn.execute(
                """
                insert into arena_events (
                    arena_run_id,
                    event_index,
                    candidate_id,
                    family,
                    family_class,
                    generator_strategy,
                    candidate_role,
                    control_kind,
                    stretch_factor,
                    event_type,
                    event_stage,
                    payload_json
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    arena_run_id,
                    event.event_index,
                    event.candidate_id,
                    event.family,
                    event.family_class,
                    event.generator_strategy,
                    event.candidate_role,
                    event.control_kind,
                    event.stretch_factor,
                    event.event_type,
                    event.event_stage,
                    json.dumps(event.payload, sort_keys=True),
                ],
            )

    def store_probe_calibration(
        self,
        arena_run_id: str,
        calibrations: list[ProbeCalibrationRecord],
    ) -> None:
        artifact_path = self._arena_artifact_root(arena_run_id) / "probe_calibration.json"
        save_json_atomic(artifact_path, calibrations)
        if not calibrations:
            return
        for calibration in calibrations:
            self.conn.execute(
                """
                insert into arena_probe_calibration (
                    arena_run_id,
                    probe_name,
                    target_probe_count,
                    negative_control_probe_count,
                    synthetic_control_probe_count,
                    target_kill_fraction,
                    negative_control_kill_fraction,
                    synthetic_control_survival_fraction,
                    target_mean_score,
                    negative_control_mean_score,
                    synthetic_control_mean_score,
                    mean_tested_neighbors,
                    calibration_status,
                    notes_json
                ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    arena_run_id,
                    calibration.probe_name,
                    calibration.target_probe_count,
                    calibration.negative_control_probe_count,
                    calibration.synthetic_control_probe_count,
                    calibration.target_kill_fraction,
                    calibration.negative_control_kill_fraction,
                    calibration.synthetic_control_survival_fraction,
                    calibration.target_mean_score,
                    calibration.negative_control_mean_score,
                    calibration.synthetic_control_mean_score,
                    calibration.mean_tested_neighbors,
                    calibration.calibration_status,
                    json.dumps(calibration.notes, sort_keys=True),
                ],
            )

    def top_arena_profiles(self, arena_run_id: str, limit: int = 20) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                arena_run_id,
                candidate_id,
                family,
                family_class,
                generator_strategy,
                candidate_role,
                control_kind,
                base_partition_text,
                first_row_robustness,
                body_robustness,
                stretch_robustness,
                witness_trajectory_json as witness_trajectory,
                stretch_witness_status,
                probe_failure_status,
                passed_stretch_gate,
                k_first_failure,
                failure_cause,
                degradation_slope,
                probe_survival_fraction,
                cross_probe_agreement,
                failure_signature,
                arena_class,
                decision_hint,
                autopsy_path
            from arena_profiles
            where arena_run_id = ?
            order by candidate_role desc, passed_stretch_gate desc, stretch_robustness desc, first_row_robustness desc nulls last, body_robustness desc nulls last
            limit ?
            """,
            [arena_run_id, limit],
        ).fetchdf()

    def arena_probe_table(self, arena_run_id: str, limit: int = 50) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                candidate_id,
                family,
                family_class,
                generator_strategy,
                candidate_role,
                control_kind,
                stretch_factor,
                target_partition_text,
                probe_name,
                result,
                robustness_score,
                method,
                rigor,
                basis,
                artifact_path
            from arena_probe_results
            where arena_run_id = ?
            order by candidate_id asc, stretch_factor asc, probe_name asc
            limit ?
            """,
            [arena_run_id, limit],
        ).fetchdf()

    def arena_event_table(self, arena_run_id: str, limit: int = 100) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                event_index,
                candidate_id,
                family,
                family_class,
                candidate_role,
                control_kind,
                stretch_factor,
                event_type,
                event_stage,
                payload_json as payload
            from arena_events
            where arena_run_id = ?
            order by event_index asc
            limit ?
            """,
            [arena_run_id, limit],
        ).fetchdf()

    def arena_calibration_table(self, arena_run_id: str) -> pd.DataFrame:
        return self.conn.execute(
            """
            select
                probe_name,
                target_probe_count,
                negative_control_probe_count,
                synthetic_control_probe_count,
                target_kill_fraction,
                negative_control_kill_fraction,
                synthetic_control_survival_fraction,
                target_mean_score,
                negative_control_mean_score,
                synthetic_control_mean_score,
                mean_tested_neighbors,
                calibration_status,
                notes_json as notes
            from arena_probe_calibration
            where arena_run_id = ?
            order by probe_name asc
            """,
            [arena_run_id],
        ).fetchdf()


def orbit_primary_score_from_payload(payload: dict[str, object]) -> float:
    from .models import HWVAnalysis

    subtests = tuple(
        ClosureSubtestResult(
            subtest_name=str(item.get("subtest_name", "unknown")),
            candidate_family=str(item.get("candidate_family", "unknown")),
            target_partition=tuple(int(value) for value in item.get("target_partition", [])),
            object_side=str(item.get("object_side", "paired")),
            result=str(item.get("result", "unknown")),
            method=str(item.get("method", "uncomputed")),
            basis=str(item.get("basis", "")),
            rigor=str(item.get("rigor", "uncomputed")),
            artifact_path=None if item.get("artifact_path") is None else str(item.get("artifact_path")),
            notes=dict(item.get("notes", {})),
            metrics=dict(item.get("metrics", {})),
        )
        for item in payload.get("closure_subtests", [])
    )

    hwv = HWVAnalysis(
        highest_weight=tuple(int(value) for value in payload.get("highest_weight", [])),
        generator=str(payload.get("generator", "stored-highest-weight")),
        witness_mode=str(payload.get("witness_mode", "legacy_partition_stretch")),
        witness_present=bool(payload.get("witness_present", False)),
        witness_gap_value=float(payload.get("witness_gap_value", 0.0)),
        witness_gap_label=str(payload.get("witness_gap_label", "uncomputed")),
        witness_gap_basis=str(payload.get("witness_gap_basis", "")),
        shape_metrics=dict(payload.get("shape_metrics", {})),
        determinant_orbit_multiplicity=payload.get("determinant_orbit_multiplicity"),
        permanent_orbit_multiplicity=payload.get("permanent_orbit_multiplicity"),
        determinant_orbit_status=str(payload.get("determinant_orbit_status", "unresolved")),
        permanent_orbit_status=str(payload.get("permanent_orbit_status", "unresolved")),
        orbit_gap_status=str(payload.get("orbit_gap_status", "unresolved")),
        orbit_gap_score=float(payload.get("orbit_gap_score", 0.0)),
        closure_lower_bound=payload.get("closure_lower_bound"),
        closure_upper_bound=payload.get("closure_upper_bound"),
        closure_status=str(payload.get("closure_status", "uncomputed")),
        orbit_hwv_nonvanishing=str(payload.get("orbit_hwv_nonvanishing", "unknown")),
        determinant_orbit_suppression=str(payload.get("determinant_orbit_suppression", "unknown")),
        localization_status=str(payload.get("localization_status", "unknown")),
        localization_method=str(payload.get("localization_method", "uncomputed")),
        localization_basis=str(payload.get("localization_basis", "")),
        localization_rigor=str(payload.get("localization_rigor", "uncomputed")),
        boundary_risk=str(payload.get("boundary_risk", "unknown")),
        boundary_method=str(payload.get("boundary_method", "uncomputed")),
        boundary_basis=str(payload.get("boundary_basis", "")),
        boundary_rigor=str(payload.get("boundary_rigor", "uncomputed")),
        closure_lower_bound_evidence=str(payload.get("closure_lower_bound_evidence", "none")),
        closure_lower_bound_method=str(payload.get("closure_lower_bound_method", "uncomputed")),
        closure_lower_bound_basis=str(payload.get("closure_lower_bound_basis", "")),
        closure_lower_bound_rigor=str(payload.get("closure_lower_bound_rigor", "uncomputed")),
        fundamental_invariant_status=str(payload.get("fundamental_invariant_status", "uncomputed")),
        closure_subtests=subtests,
        boundary_notes=dict(payload.get("boundary_notes", {})),
    )
    return orbit_primary_score(hwv)
