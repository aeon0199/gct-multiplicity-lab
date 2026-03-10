from gct_multiplicity_lab.partitions import (
    first_row_ratio,
    nearest_rectangle_distance,
    normalize_partition,
    shape_features,
    stretch_partition,
    tail_flatness,
)


def test_partition_helpers() -> None:
    partition = normalize_partition([2, 6, 2, 0])
    assert partition == (6, 2, 2)
    assert stretch_partition(partition, 3) == (18, 6, 6)
    assert first_row_ratio(partition) == 0.6
    assert tail_flatness(partition) == 1.0
    assert nearest_rectangle_distance((4, 4, 4)) == 0.0


def test_shape_features_are_stable() -> None:
    features = shape_features((7, 3, 2), row_budget=4)
    assert features["weight"] == 12.0
    assert features["rows"] == 3.0
    assert 0.58 < features["first_row_ratio"] < 0.59
    assert 0.0 <= features["rectangle_distance"] <= 1.0
