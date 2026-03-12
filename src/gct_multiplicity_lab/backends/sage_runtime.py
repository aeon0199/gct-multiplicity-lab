from __future__ import annotations

from collections import Counter
from functools import lru_cache
from math import factorial
from typing import Any

from sage.all import Partitions, QQ, Partition, SymmetricFunctions
from sage.libs.symmetrica.all import plethysm as symmetrica_plethysm

from ..witness_modes import effective_degree, padding_shift as witness_padding_shift, witness_spec

SCHUR = SymmetricFunctions(QQ).s()
POWER = SymmetricFunctions(QQ).p()


def _normalize_partition(parts: list[int] | tuple[int, ...]) -> tuple[int, ...]:
    cleaned = [int(part) for part in parts if int(part) > 0]
    return tuple(sorted(cleaned, reverse=True))


def _z_value(partition: tuple[int, ...]) -> int:
    counts = Counter(partition)
    value = 1
    for cycle_length, multiplicity in counts.items():
        value *= (cycle_length**multiplicity) * factorial(multiplicity)
    return value


def _square_cycle_type(partition: tuple[int, ...]) -> tuple[int, ...]:
    result: list[int] = []
    for cycle_length in partition:
        if cycle_length % 2 == 1:
            result.append(cycle_length)
        else:
            result.extend([cycle_length // 2, cycle_length // 2])
    return _normalize_partition(result)


@lru_cache(maxsize=None)
def _part(partition: tuple[int, ...]):
    return Partition(partition)


@lru_cache(maxsize=None)
def _character_value_cache(partition: tuple[int, ...]) -> dict[tuple[int, ...], int]:
    expanded = POWER(SCHUR[_part(partition)])
    values: dict[tuple[int, ...], int] = {}
    for cycle_type in Partitions(sum(partition)):
        cycle_key = tuple(int(value) for value in cycle_type)
        coefficient = expanded.coefficient(_part(cycle_key))
        if coefficient:
            values[cycle_key] = int(coefficient * _z_value(cycle_key))
    return values


def _character_value(partition: tuple[int, ...], cycle_type: tuple[int, ...]) -> int:
    return _character_value_cache(partition).get(cycle_type, 0)


@lru_cache(maxsize=None)
def _ordinary_rectangular_kronecker(rectangle: tuple[int, ...], lam: tuple[int, ...]) -> int:
    expression = SCHUR[_part(rectangle)].kronecker_product(SCHUR[_part(rectangle)])
    return int(expression.coefficient(_part(lam)))


@lru_cache(maxsize=None)
def _symmetric_rectangular_kronecker(rectangle: tuple[int, ...], lam: tuple[int, ...]) -> int:
    total = 0
    for cycle_type in Partitions(sum(rectangle)):
        cycle_key = tuple(int(value) for value in cycle_type)
        squared_cycle_key = _square_cycle_type(cycle_key)
        char_lam = _character_value(lam, cycle_key)
        char_rect = _character_value(rectangle, cycle_key)
        char_rect_squared = _character_value(rectangle, squared_cycle_key)
        total += char_lam * (char_rect**2 + char_rect_squared) / (2 * _z_value(cycle_key))
    return int(total)


@lru_cache(maxsize=None)
def _plethysm_expression(degree: int, size: int):
    return symmetrica_plethysm(SCHUR[degree], SCHUR[size])


@lru_cache(maxsize=None)
def _plethysm_coefficient(degree: int, size: int, lam: tuple[int, ...]) -> int:
    if sum(lam) != degree * size:
        return 0
    return int(_plethysm_expression(degree, size).coefficient(_part(lam)))


def compute_determinant_signal(payload: dict[str, Any]) -> dict[str, Any]:
    partition = _normalize_partition(payload["partition"])
    N = int(payload["N"])
    degree = int(payload["degree"])
    stretch_factor = int(payload.get("stretch_factor", 1))
    witness_mode = str(payload.get("witness_mode", "legacy_partition_stretch"))
    spec = witness_spec(witness_mode)
    effective = effective_degree(witness_mode, degree=degree, stretch_factor=stretch_factor)
    rectangle = tuple([effective] * N)
    ordinary = _ordinary_rectangular_kronecker(rectangle, partition)
    symmetric = _symmetric_rectangular_kronecker(rectangle, partition)
    suppression_score = round(100.0 / (1.0 + symmetric + 0.5 * ordinary), 3)
    return {
        "suppression_score": suppression_score,
        "details": {
            "label": "exact determinant-side witness signal",
            "method": "Sage Schur Kronecker + symmetric-character formula",
            "witness_mode": witness_mode,
            "witness_summary": spec.summary,
            "stretch_factor": stretch_factor,
            "effective_degree": effective,
            "rectangle_partition": list(rectangle),
            "ordinary_rectangular_kronecker": ordinary,
            "symmetric_rectangular_kronecker": symmetric,
            "candidate_partition": list(partition),
        },
    }


def compute_permanent_signal(payload: dict[str, Any]) -> dict[str, Any]:
    partition = _normalize_partition(payload["partition"])
    base_partition = _normalize_partition(payload.get("base_partition", payload["partition"]))
    n = int(payload["n"])
    N = int(payload["N"])
    degree = int(payload["degree"])
    stretch_factor = int(payload.get("stretch_factor", 1))
    witness_mode = str(payload.get("witness_mode", "legacy_partition_stretch"))
    spec = witness_spec(witness_mode)
    effective = effective_degree(witness_mode, degree=degree, stretch_factor=stretch_factor)
    padding_shift = witness_padding_shift(
        witness_mode,
        degree=degree,
        n=n,
        N=N,
        stretch_factor=stretch_factor,
    )
    if witness_mode == "no_padding_control":
        trimmed_partition = partition
        trimmed_valid = sum(trimmed_partition) == effective * N
        trimmed_coeff = _plethysm_coefficient(effective, N, trimmed_partition) if trimmed_valid else 0
        ambient_coeff = trimmed_coeff
        combined_signal = float(ambient_coeff)
    else:
        trimmed_first_row = partition[0] - padding_shift if partition else -1
        trimmed_partition = _normalize_partition([trimmed_first_row] + list(partition[1:]))
        trimmed_valid = trimmed_first_row >= 0 and sum(trimmed_partition) == effective * n
        trimmed_coeff = _plethysm_coefficient(effective, n, trimmed_partition) if trimmed_valid else 0
        ambient_coeff = _plethysm_coefficient(effective, N, partition)
        if witness_mode == "fixed_degree":
            combined_signal = float(trimmed_coeff)
        else:
            combined_signal = float(ambient_coeff)
            if padding_shift > 0:
                combined_signal = trimmed_coeff + 0.35 * ambient_coeff
    positivity_score = round(100.0 * combined_signal / (1.0 + combined_signal), 3)
    return {
        "positivity_score": positivity_score,
        "details": {
            "label": "exact permanent-side witness signal",
            "method": "Symmetrica plethysm on ambient and padding-trimmed partitions",
            "witness_mode": witness_mode,
            "witness_summary": spec.summary,
            "stretch_factor": stretch_factor,
            "effective_degree": effective,
            "base_partition": list(base_partition),
            "candidate_partition": list(partition),
            "padding_shift": padding_shift,
            "trimmed_partition": list(trimmed_partition),
            "trimmed_partition_valid": trimmed_valid,
            "unpadded_plethysm_coefficient": trimmed_coeff,
            "ambient_plethysm_coefficient": ambient_coeff,
        },
    }
