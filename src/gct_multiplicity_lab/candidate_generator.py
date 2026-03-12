from __future__ import annotations

from collections import defaultdict

from .models import Candidate, ScanConfig, SearchSlice
from .partitions import normalize_partition, partition_weight, shape_features


def iter_search_slices(config: ScanConfig) -> list[SearchSlice]:
    slices: list[SearchSlice] = []
    for n in config.n_values:
        for N in range(n, config.n_max_factor * n + 1):
            for degree in config.degree_values:
                slices.append(SearchSlice(n=n, N=N, degree=degree))
    return slices


def _hook_plus_block(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    for a in range(1, total):
        for ones in range(0, max(0, max_rows - 1)):
            L = total - a - ones
            if L < a or L <= 0:
                continue
            partition = normalize_partition([L, a] + [1] * ones)
            if len(partition) > max_rows:
                continue
            candidates.append((partition, {"a": a, "ones": ones}))
    return candidates


def _fat_rows(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    if max_rows < 2:
        return candidates

    for a in range(1, total):
        L = total - a
        if L < a:
            continue
        candidates.append(((L, a), {"rows": 2}))

    if max_rows < 3:
        return candidates

    for a in range(1, total):
        for b in range(1, a + 1):
            L = total - a - b
            if L < a or L <= 0:
                continue
            candidates.append(((L, a, b), {"rows": 3}))
    return candidates


def _long_first_row_rect_tail(
    total: int, max_rows: int
) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    for tail_rows in range(1, max_rows):
        for tail_block in range(1, total):
            L = total - tail_rows * tail_block
            if L < tail_block or L <= 0:
                continue
            partition = (L,) + (tail_block,) * tail_rows
            candidates.append((partition, {"tail_rows": tail_rows, "tail_block": tail_block}))
    return candidates


def _paired_equal_tail(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    for pair_count in (1, 2):
        tail_rows = 2 * pair_count
        if tail_rows + 1 > max_rows:
            continue
        for block in range(1, total):
            L = total - tail_rows * block
            if L <= 0 or L < block:
                continue
            partition = (L,) + (block,) * tail_rows
            candidates.append((partition, {"pair_count": pair_count, "block": block}))
    return candidates


def _paired_even_tail(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    for pair_count in (1, 2):
        tail_rows = 2 * pair_count
        if tail_rows + 1 > max_rows:
            continue
        for block in range(2, total, 2):
            L = total - tail_rows * block
            if L <= 0 or L < block:
                continue
            partition = (L,) + (block,) * tail_rows
            candidates.append((partition, {"pair_count": pair_count, "even_block": block}))
    return candidates


def _paired_block_pairs(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    if max_rows < 5:
        return candidates
    for a in range(1, total):
        for b in range(1, a + 1):
            L = total - 2 * a - 2 * b
            if L <= 0 or L < a:
                continue
            partition = (L, a, a, b, b)
            candidates.append((partition, {"a": a, "b": b}))
    return candidates


def _ultra_thin_pairs(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    if max_rows < 3:
        return candidates
    for unit in (2, 3, 4):
        L = total - 2 * unit
        if L <= 0 or L < unit:
            continue
        candidates.append(((L, unit, unit), {"unit": unit, "body_rows": 2}))
    return candidates


def _ultra_thin_quads(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    if max_rows < 5:
        return candidates
    for unit in (2, 3):
        L = total - 4 * unit
        if L <= 0 or L < unit:
            continue
        candidates.append(((L, unit, unit, unit, unit), {"unit": unit, "body_rows": 4}))
    return candidates


def _ultra_thin_even_mini(total: int, max_rows: int) -> list[tuple[tuple[int, ...], dict[str, int]]]:
    candidates: list[tuple[tuple[int, ...], dict[str, int]]] = []
    if max_rows < 3:
        return candidates
    for major, minor in ((4, 2), (6, 2), (4, 4)):
        L = total - major - minor
        if L <= 0 or L < major:
            continue
        partition = normalize_partition([L, major, minor])
        candidates.append((partition, {"major": major, "minor": minor, "body_rows": 2}))
    return candidates


def _family_metadata(name: str) -> tuple[str, str]:
    if name in {"hook_plus_block", "fat_rows", "long_first_row_rect_tail"}:
        return ("benchmark::legacy_local_winner", "legacy_local_winner_v1")
    if name in {"paired_equal_tail", "paired_even_tail", "paired_block_pairs"}:
        return ("target::stretch_persistent", "stretch_persistent_v1")
    if name in {"ultra_thin_pairs", "ultra_thin_quads", "ultra_thin_even_mini"}:
        return ("target::ultra_thin_bounded_body", "ultra_thin_v1")
    raise KeyError(name)


def generate_candidates(search_slice: SearchSlice, config: ScanConfig) -> list[Candidate]:
    total = search_slice.weight
    family_map: dict[tuple[int, ...], set[str]] = defaultdict(set)
    family_class_map: dict[tuple[int, ...], set[str]] = defaultdict(set)
    strategy_map: dict[tuple[int, ...], set[str]] = defaultdict(set)
    params_map: dict[tuple[int, ...], dict[str, int]] = {}

    family_generators = {
        "hook_plus_block": _hook_plus_block,
        "fat_rows": _fat_rows,
        "long_first_row_rect_tail": _long_first_row_rect_tail,
        "paired_equal_tail": _paired_equal_tail,
        "paired_even_tail": _paired_even_tail,
        "paired_block_pairs": _paired_block_pairs,
        "ultra_thin_pairs": _ultra_thin_pairs,
        "ultra_thin_quads": _ultra_thin_quads,
        "ultra_thin_even_mini": _ultra_thin_even_mini,
    }

    for family in config.families:
        generator = family_generators[family]
        family_class, strategy = _family_metadata(family)
        for partition, params in generator(total, config.max_rows):
            if partition_weight(partition) != total:
                continue
            features = shape_features(partition, row_budget=config.max_rows)
            if features["first_row_ratio"] < config.min_first_row_ratio:
                continue
            family_map[partition].add(family)
            family_class_map[partition].add(family_class)
            strategy_map[partition].add(strategy)
            params_map.setdefault(partition, params)

    candidates: list[Candidate] = []
    for partition in sorted(family_map, reverse=True):
        features = shape_features(partition, row_budget=config.max_rows)
        features["padding_gap"] = float(search_slice.padding_gap)
        families = "|".join(sorted(family_map[partition]))
        family_class = "|".join(sorted(family_class_map[partition]))
        strategy_priority = ("ultra_thin_v1", "stretch_persistent_v1", "legacy_local_winner_v1")
        generator_strategy = next(
            (
                strategy_name
                for strategy_name in strategy_priority
                if strategy_name in strategy_map[partition]
            ),
            "|".join(sorted(strategy_map[partition])),
        )
        candidates.append(
            Candidate(
                search_slice=search_slice,
                family=families,
                partition=partition,
                features=features,
                family_params=params_map[partition],
                family_class=family_class,
                generator_strategy=generator_strategy,
                candidate_role="target",
                witness_mode=config.witness_mode,
                stretch_factor=1,
                base_partition=partition,
                lineage={
                    "source": "generator",
                    "family_labels": sorted(family_map[partition]),
                    "family_classes": sorted(family_class_map[partition]),
                    "generator_strategies": sorted(strategy_map[partition]),
                    "family_params": params_map[partition],
                    "witness_mode": config.witness_mode,
                    "base_partition": list(partition),
                },
            )
        )
    return candidates
