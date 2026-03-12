from __future__ import annotations

from dataclasses import dataclass

from .models import DeterminantSignal, PermanentSignal


@dataclass(frozen=True)
class WitnessSpec:
    name: str
    stretch_semantics: str
    determinant_object: str
    permanent_object: str
    padding_semantics: str
    gap_semantics: str
    summary: str


WITNESS_SPECS: dict[str, WitnessSpec] = {
    "legacy_partition_stretch": WitnessSpec(
        name="legacy_partition_stretch",
        stretch_semantics="Stretch only the partition; keep degree fixed.",
        determinant_object="Rectangular Kronecker coefficient for fixed rectangle (d)^N.",
        permanent_object="Fixed-degree plethysm s_d[s_n] on ambient and padding-trimmed partitions.",
        padding_semantics="Use fixed padding shift d(N-n) even as the partition stretches.",
        gap_semantics="Binary gap: determinant suppressed and permanent-side witness nonzero.",
        summary="Current repo semantics, preserved as the baseline for comparison.",
    ),
    "degree_coupled_stretch": WitnessSpec(
        name="degree_coupled_stretch",
        stretch_semantics="Stretch the partition and scale the degree with k.",
        determinant_object="Rectangular Kronecker coefficient for rectangle (dk)^N.",
        permanent_object="Plethysm s_(dk)[s_n] on ambient and padding-trimmed partitions.",
        padding_semantics="Scale padding shift linearly with k as dk(N-n).",
        gap_semantics="Binary gap: determinant suppressed and permanent-side witness nonzero.",
        summary="Autopsy-style semantics where stretch changes the algebraic object on both sides.",
    ),
    "fixed_degree": WitnessSpec(
        name="fixed_degree",
        stretch_semantics="Stretch the partition while keeping the degree fixed on both sides.",
        determinant_object="Rectangular Kronecker coefficient for fixed rectangle (d)^N.",
        permanent_object="Strict fixed-degree plethysm s_d[s_n] using the padding-trimmed partition only.",
        padding_semantics="Use fixed padding shift d(N-n) and drop the ambient blend term.",
        gap_semantics="Binary gap: determinant suppressed and strict fixed-degree permanent witness nonzero.",
        summary="A stricter fixed-degree witness that removes the legacy ambient fallback.",
    ),
    "ratio_growth": WitnessSpec(
        name="ratio_growth",
        stretch_semantics="Scale degree with k and compare growth through a ratio-like witness signal.",
        determinant_object="Rectangular Kronecker coefficient for rectangle (dk)^N.",
        permanent_object="Plethysm s_(dk)[s_n] on ambient and padding-trimmed partitions.",
        padding_semantics="Scale padding shift linearly with k as dk(N-n).",
        gap_semantics="Ratio witness: permanent-side mass should dominate determinant-side mass.",
        summary="Exploratory growth witness that relaxes binary vanishing into relative advantage.",
    ),
    "no_padding_control": WitnessSpec(
        name="no_padding_control",
        stretch_semantics="Scale degree with k and skip the padding trim entirely.",
        determinant_object="Rectangular Kronecker coefficient for rectangle (dk)^N.",
        permanent_object="Ambient plethysm coefficient without padding trim.",
        padding_semantics="No padding shift; use the raw ambient partition as a diagnostic control.",
        gap_semantics="Binary diagnostic gap on the raw ambient comparison.",
        summary="Control witness used to separate padding brittleness from ambient signal absence.",
    ),
}


def list_witness_modes() -> tuple[str, ...]:
    return tuple(WITNESS_SPECS)


def witness_spec(mode: str) -> WitnessSpec:
    try:
        return WITNESS_SPECS[mode]
    except KeyError as exc:
        raise ValueError(f"Unknown witness mode: {mode}") from exc


def front_door_stretch_factor(mode: str) -> int:
    return 2 if mode == "ratio_growth" else 1


def emergence_first(mode: str) -> bool:
    return front_door_stretch_factor(mode) > 1


def trajectory_policy(mode: str, witness_by_factor: dict[int, bool]) -> dict[str, object]:
    normalized = {int(factor): bool(value) for factor, value in witness_by_factor.items()}
    ordered_factors = sorted(normalized)
    front_door = front_door_stretch_factor(mode)
    k1 = normalized.get(1)
    k2 = normalized.get(2)
    k3 = normalized.get(3)

    if mode == "ratio_growth":
        if not normalized.get(front_door, False):
            return {
                "front_door_factor": front_door,
                "passed_front_door": False,
                "stretch_witness_status": "failed_at_k2",
                "k_first_failure": 2,
                "failure_cause_summary": "stretch_at_k2",
                "emergence_at_front_door": False,
                "witness_present_k1": k1,
                "witness_present_k2": k2,
                "witness_present_k3": k3,
            }

        later_failure = next(
            (factor for factor in ordered_factors if factor > front_door and not normalized.get(factor, False)),
            None,
        )
        if later_failure is not None:
            return {
                "front_door_factor": front_door,
                "passed_front_door": True,
                "stretch_witness_status": "failed_after_k2",
                "k_first_failure": later_failure,
                "failure_cause_summary": "stretch_after_k2",
                "emergence_at_front_door": not normalized.get(1, False),
                "witness_present_k1": k1,
                "witness_present_k2": k2,
                "witness_present_k3": k3,
            }

        return {
            "front_door_factor": front_door,
            "passed_front_door": True,
            "stretch_witness_status": "survived_all_tested_stretches",
            "k_first_failure": None,
            "failure_cause_summary": (
                "emerged_at_k2" if not normalized.get(1, False) else "survived_all_tested_stretches"
            ),
            "emergence_at_front_door": not normalized.get(1, False),
            "witness_present_k1": k1,
            "witness_present_k2": k2,
            "witness_present_k3": k3,
        }

    first_failure = next((factor for factor in ordered_factors if not normalized.get(factor, False)), None)
    if first_failure is None:
        stretch_witness_status = "survived_all_tested_stretches"
        failure_cause_summary = "survived_all_tested_stretches"
        passed_front_door = True
    elif first_failure == 1:
        stretch_witness_status = "failed_at_k1"
        failure_cause_summary = "stretch_at_k1"
        passed_front_door = False
    elif first_failure == 2:
        stretch_witness_status = "failed_at_k2"
        failure_cause_summary = "stretch_at_k2"
        passed_front_door = False
    else:
        stretch_witness_status = "failed_after_k2"
        failure_cause_summary = "stretch_after_k2"
        passed_front_door = True
    return {
        "front_door_factor": front_door,
        "passed_front_door": passed_front_door,
        "stretch_witness_status": stretch_witness_status,
        "k_first_failure": first_failure,
        "failure_cause_summary": failure_cause_summary,
        "emergence_at_front_door": False,
        "witness_present_k1": k1,
        "witness_present_k2": k2,
        "witness_present_k3": k3,
    }


def effective_degree(mode: str, *, degree: int, stretch_factor: int) -> int:
    if mode in {"degree_coupled_stretch", "ratio_growth", "no_padding_control"}:
        return degree * max(1, stretch_factor)
    return degree


def padding_shift(mode: str, *, degree: int, n: int, N: int, stretch_factor: int) -> int:
    if mode == "no_padding_control":
        return 0
    return effective_degree(mode, degree=degree, stretch_factor=stretch_factor) * max(0, N - n)


def determinant_mass(signal: DeterminantSignal) -> int | None:
    for key in ("symmetric_rectangular_kronecker", "ordinary_rectangular_kronecker"):
        value = signal.details.get(key)
        if value is not None:
            return int(value)
    return None


def permanent_mass(signal: PermanentSignal) -> int | None:
    values = [
        signal.details.get("unpadded_plethysm_coefficient"),
        signal.details.get("ambient_plethysm_coefficient"),
    ]
    present = [int(value) for value in values if value is not None]
    return None if not present else max(present)


def witness_gap(mode: str, determinant: DeterminantSignal, permanent: PermanentSignal) -> dict[str, object]:
    det_mass = determinant_mass(determinant)
    perm_mass = permanent_mass(permanent)
    det_suppressed = det_mass == 0 if det_mass is not None else False
    perm_positive = perm_mass is not None and perm_mass > 0

    if mode == "ratio_growth":
        if det_mass is None or perm_mass is None:
            return {
                "present": False,
                "value": 0.0,
                "label": "ratio-unavailable",
                "basis": "Exact multiplicities are unavailable, so the ratio witness cannot be evaluated.",
                "orbit_gap_status": "proxy_only",
            }
        ratio_value = round((1.0 + perm_mass) / (1.0 + det_mass), 3)
        present = perm_positive and ratio_value > 1.0
        label = "ratio-gap" if present else "ratio-not-favorable"
        basis = (
            f"Permanent mass {perm_mass} and determinant mass {det_mass} give ratio {(1.0 + perm_mass):.3f}/"
            f"{(1.0 + det_mass):.3f} = {ratio_value:.3f}."
        )
        orbit_gap_status = "ratio_gap" if present else ("shared_positive" if perm_positive else "unresolved")
        return {
            "present": present,
            "value": ratio_value,
            "label": label,
            "basis": basis,
            "orbit_gap_status": orbit_gap_status,
        }

    present = det_suppressed and perm_positive
    if det_mass is None or perm_mass is None:
        label = "proxy-only"
        orbit_gap_status = "proxy_only"
        basis = "Exact multiplicities are unavailable, so the binary witness is unresolved."
        value = 0.0
    else:
        label = "binary-gap" if present else "binary-no-gap"
        orbit_gap_status = "candidate_gap" if present else (
            "shared_positive" if perm_positive else ("fully_suppressed" if det_suppressed else "unresolved")
        )
        basis = (
            f"Determinant mass {det_mass} and permanent mass {perm_mass} "
            f"{'do' if present else 'do not'} realize a binary gap."
        )
        value = float(perm_mass - det_mass)
    return {
        "present": present,
        "value": value,
        "label": label,
        "basis": basis,
        "orbit_gap_status": orbit_gap_status,
    }
