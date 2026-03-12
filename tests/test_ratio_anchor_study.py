from gct_multiplicity_lab.ratio_anchor_study import RatioAnchorPoint, ratio_anchor_specs


def test_ratio_anchor_specs_cover_anchor_neighbors_analogs_and_benchmarks() -> None:
    specs = ratio_anchor_specs()
    buckets = {spec.bucket for spec in specs}
    labels = {spec.label for spec in specs}

    assert "anchor" in buckets
    assert "same_weight_neighbor" in buckets
    assert "scaled_analog" in buckets
    assert "benchmark_control" in buckets
    assert "anchor_6_4" in labels
    assert "neighbor_7_3" in labels
    assert "analog_n6_7_5" in labels
    assert "benchmark_6_6" in labels


def test_ratio_anchor_point_can_represent_k_trajectory_values() -> None:
    point = RatioAnchorPoint(
        label="anchor_6_4",
        bucket="anchor",
        n=3,
        N=5,
        degree=2,
        k=2,
        partition=(12, 8),
        determinant_mass=1,
        permanent_mass=2,
        determinant_score=33.333,
        permanent_score=62.963,
        ratio=1.5,
        witness_present=True,
        witness_label="ratio-gap",
        effective_degree=4,
        padding_shift=8,
        notes="test",
    )

    assert point.ratio == 1.5
    assert point.witness_present is True
    assert point.k == 2
