from __future__ import annotations

from .models import Partition


def normalize_partition(parts: list[int] | tuple[int, ...]) -> Partition:
    cleaned = [int(part) for part in parts if int(part) > 0]
    return tuple(sorted(cleaned, reverse=True))


def partition_weight(partition: Partition) -> int:
    return sum(partition)


def row_count(partition: Partition) -> int:
    return len(partition)


def stretch_partition(partition: Partition, factor: int) -> Partition:
    return tuple(value * factor for value in partition)


def partition_text(partition: Partition) -> str:
    return "(" + ", ".join(str(value) for value in partition) + ")"


def first_row_ratio(partition: Partition) -> float:
    total = partition_weight(partition)
    if total == 0:
        return 0.0
    return partition[0] / total


def row_pressure(partition: Partition, row_budget: int) -> float:
    if row_budget <= 0:
        return 1.0
    overflow = max(0, row_count(partition) - row_budget)
    return min(1.0, overflow / row_budget)


def tail_flatness(partition: Partition) -> float:
    tail = partition[1:]
    if not tail:
        return 1.0
    mean = sum(tail) / len(tail)
    variance = sum((value - mean) ** 2 for value in tail) / len(tail)
    return 1.0 / (1.0 + variance)


def _divisors(total: int) -> list[int]:
    divisors: list[int] = []
    for value in range(1, total + 1):
        if total % value == 0:
            divisors.append(value)
    return divisors


def nearest_rectangle_distance(partition: Partition) -> float:
    total = partition_weight(partition)
    if total == 0:
        return 0.0

    best = float("inf")
    for rows in _divisors(total):
        cols = total // rows
        padded_length = max(rows, len(partition))
        rectangle = (cols,) * rows + (0,) * (padded_length - rows)
        padded_partition = partition + (0,) * (padded_length - len(partition))
        distance = sum(
            abs(a - b) for a, b in zip(padded_partition, rectangle, strict=True)
        ) / total
        if distance < best:
            best = distance
    return best


def shape_features(partition: Partition, row_budget: int) -> dict[str, float]:
    return {
        "weight": float(partition_weight(partition)),
        "rows": float(row_count(partition)),
        "first_row_ratio": first_row_ratio(partition),
        "tail_flatness": tail_flatness(partition),
        "rectangle_distance": nearest_rectangle_distance(partition),
        "row_pressure": row_pressure(partition, row_budget),
    }
