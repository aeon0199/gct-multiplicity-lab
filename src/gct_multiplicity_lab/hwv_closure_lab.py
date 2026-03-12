from __future__ import annotations

from .backends.base import DeterminantBackend, PermanentBackend
from .closure_subtests import (
    build_closure_subtests,
    derive_closure_evidence,
    determinant_orbit_multiplicity,
    permanent_orbit_multiplicity,
)
from .models import Candidate, DeterminantSignal, HWVAnalysis, PermanentSignal
from .witness_modes import witness_gap


def _shape_metrics(candidate: Candidate, padding_shift: int) -> dict[str, float | int | bool]:
    partition = candidate.partition
    first_row = partition[0] if partition else 0
    body_size = sum(partition[1:])
    return {
        "weight": sum(partition),
        "first_row": first_row,
        "body_size": body_size,
        "row_count": len(partition),
        "padding_shift": padding_shift,
        "first_row_minus_body": first_row - body_size,
        "long_first_row": bool(first_row > body_size),
    }


def _orbit_gap_score(det_multiplicity: int | None, perm_multiplicity: int | None) -> float:
    if det_multiplicity is None or perm_multiplicity is None:
        return 0.0
    det_suppression = 100.0 / (1.0 + det_multiplicity)
    perm_strength = 100.0 * perm_multiplicity / (1.0 + perm_multiplicity)
    return round(0.55 * det_suppression + 0.45 * perm_strength, 3)


def _orbit_hwv_nonvanishing_status(perm_status: str) -> str:
    if perm_status == "certified_nonzero":
        return "yes"
    if perm_status == "vanished":
        return "no"
    return "unknown"


def _determinant_orbit_suppression_status(det_status: str) -> str:
    if det_status == "suppressed":
        return "yes"
    if det_status == "present":
        return "no"
    return "unknown"


def analyze_hwv_orbit_closure(
    candidate: Candidate,
    determinant: DeterminantSignal,
    permanent: PermanentSignal,
    det_backend: DeterminantBackend | None = None,
    perm_backend: PermanentBackend | None = None,
    include_body_diffusion: bool = False,
) -> HWVAnalysis:
    highest_weight = candidate.partition
    padding_shift = int(
        permanent.details.get(
            "padding_shift",
            candidate.search_slice.degree * max(0, candidate.search_slice.N - candidate.search_slice.n),
        )
    )
    shape_metrics = _shape_metrics(candidate, padding_shift)

    det_multiplicity = determinant_orbit_multiplicity(determinant)
    perm_multiplicity = permanent_orbit_multiplicity(permanent)

    if det_multiplicity is None:
        det_status = "proxy_only"
    elif det_multiplicity == 0:
        det_status = "suppressed"
    else:
        det_status = "present"

    if perm_multiplicity is None:
        perm_status = "proxy_only"
    elif perm_multiplicity > 0:
        perm_status = "certified_nonzero"
    else:
        perm_status = "vanished"

    witness_result = witness_gap(candidate.witness_mode, determinant, permanent)
    if det_status == "suppressed" and perm_status == "certified_nonzero":
        default_orbit_gap_status = "candidate_gap"
    elif det_status == "present" and perm_status == "certified_nonzero":
        default_orbit_gap_status = "shared_positive"
    elif det_status == "suppressed" and perm_status == "vanished":
        default_orbit_gap_status = "fully_suppressed"
    elif "proxy_only" in (det_status, perm_status):
        default_orbit_gap_status = "proxy_only"
    else:
        default_orbit_gap_status = "unresolved"
    orbit_gap_status = str(witness_result.get("orbit_gap_status", default_orbit_gap_status))

    orbit_hwv_nonvanishing = _orbit_hwv_nonvanishing_status(perm_status)
    determinant_orbit_suppression = _determinant_orbit_suppression_status(det_status)

    if perm_status == "certified_nonzero":
        closure_status = "needs_localization_check"
        fundamental_invariant_status = "uncomputed"
    elif perm_status == "vanished":
        closure_status = "no_orbit_certificate"
        fundamental_invariant_status = "not_triggered"
    else:
        closure_status = "uncomputed"
        fundamental_invariant_status = "not_available"

    closure_subtests = build_closure_subtests(
        candidate=candidate,
        orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
        determinant_orbit_suppression=determinant_orbit_suppression,
        fundamental_invariant_status=fundamental_invariant_status,
        det_backend=det_backend,
        perm_backend=perm_backend,
        include_body_diffusion=include_body_diffusion,
    )
    closure_evidence = derive_closure_evidence(
        subtests=closure_subtests,
        orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
        determinant_orbit_suppression=determinant_orbit_suppression,
    )

    if closure_evidence["localization_status"] == "required":
        warning = (
            "Orbit certificate is positive; closure relevance still depends on localization / boundary behavior."
        )
        orbit_vs_closure_gap = True
    elif closure_evidence["localization_status"] == "not_required":
        warning = "No localization dependency is currently needed for the recorded evidence state."
        orbit_vs_closure_gap = False
    else:
        warning = "Only proxy evidence is available; closure bookkeeping is deferred."
        orbit_vs_closure_gap = True

    boundary_notes = {
        "warning": warning,
        "orbit_vs_closure_gap": orbit_vs_closure_gap,
        "localization_status": closure_evidence["localization_status"],
        "boundary_risk": closure_evidence["boundary_risk"],
        "closure_lower_bound_evidence": closure_evidence["closure_lower_bound_evidence"],
    }

    return HWVAnalysis(
        highest_weight=highest_weight,
        generator="partition-highest-weight",
        witness_mode=candidate.witness_mode,
        witness_present=bool(witness_result["present"]),
        witness_gap_value=float(witness_result["value"]),
        witness_gap_label=str(witness_result["label"]),
        witness_gap_basis=str(witness_result["basis"]),
        shape_metrics=shape_metrics,
        determinant_orbit_multiplicity=det_multiplicity,
        permanent_orbit_multiplicity=perm_multiplicity,
        determinant_orbit_status=det_status,
        permanent_orbit_status=perm_status,
        orbit_gap_status=orbit_gap_status,
        orbit_gap_score=max(
            _orbit_gap_score(det_multiplicity, perm_multiplicity),
            round(20.0 * float(witness_result["value"]), 3)
            if candidate.witness_mode == "ratio_growth"
            else 0.0,
        ),
        closure_lower_bound=0,
        closure_upper_bound=None,
        closure_status=closure_status,
        orbit_hwv_nonvanishing=orbit_hwv_nonvanishing,
        determinant_orbit_suppression=determinant_orbit_suppression,
        localization_status=closure_evidence["localization_status"],
        localization_method=closure_evidence["localization_method"],
        localization_basis=closure_evidence["localization_basis"],
        localization_rigor=closure_evidence["localization_rigor"],
        boundary_risk=closure_evidence["boundary_risk"],
        boundary_method=closure_evidence["boundary_method"],
        boundary_basis=closure_evidence["boundary_basis"],
        boundary_rigor=closure_evidence["boundary_rigor"],
        closure_lower_bound_evidence=closure_evidence["closure_lower_bound_evidence"],
        closure_lower_bound_method=closure_evidence["closure_lower_bound_method"],
        closure_lower_bound_basis=closure_evidence["closure_lower_bound_basis"],
        closure_lower_bound_rigor=closure_evidence["closure_lower_bound_rigor"],
        fundamental_invariant_status=fundamental_invariant_status,
        closure_subtests=closure_subtests,
        boundary_notes=boundary_notes,
    )
