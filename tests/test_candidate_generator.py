from pathlib import Path

from gct_multiplicity_lab.candidate_generator import generate_candidates
from gct_multiplicity_lab.models import ScanConfig, SearchSlice


def test_stretch_persistent_families_are_generated_with_strategy_tags(tmp_path: Path) -> None:
    config = ScanConfig(
        scan_name="generator-test",
        n_values=(3,),
        n_max_factor=1,
        degree_values=(2,),
        stretch_factors=(1, 2, 3),
        max_rows=5,
        min_first_row_ratio=0.4,
        families=("paired_equal_tail", "paired_even_tail", "paired_block_pairs", "fat_rows"),
        det_backend="structural-proxy",
        perm_backend="structural-proxy",
        database_path=tmp_path / "results.duckdb",
        markdown_report_path=tmp_path / "report.md",
        plot_path=tmp_path / "plot.png",
    )
    candidates = generate_candidates(SearchSlice(n=3, N=4, degree=2), config)
    assert candidates
    assert any(candidate.generator_strategy == "stretch_persistent_v1" for candidate in candidates)
    assert any("target::stretch_persistent" in candidate.family_class for candidate in candidates)
    assert any("benchmark::legacy_local_winner" in candidate.family_class for candidate in candidates)


def test_ultra_thin_families_are_generated_with_ultra_thin_strategy(tmp_path: Path) -> None:
    config = ScanConfig(
        scan_name="ultra-thin-generator-test",
        n_values=(3,),
        n_max_factor=1,
        degree_values=(2,),
        stretch_factors=(1, 2, 3),
        max_rows=5,
        min_first_row_ratio=0.4,
        families=("ultra_thin_pairs", "ultra_thin_quads", "ultra_thin_even_mini", "fat_rows"),
        det_backend="structural-proxy",
        perm_backend="structural-proxy",
        database_path=tmp_path / "results-ultra.duckdb",
        markdown_report_path=tmp_path / "report-ultra.md",
        plot_path=tmp_path / "plot-ultra.png",
    )
    candidates = generate_candidates(SearchSlice(n=3, N=4, degree=2), config)
    assert candidates
    assert any(candidate.generator_strategy == "ultra_thin_v1" for candidate in candidates)
    assert any("target::ultra_thin_bounded_body" in candidate.family_class for candidate in candidates)
