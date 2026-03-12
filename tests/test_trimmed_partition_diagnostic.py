import json
from pathlib import Path

from gct_multiplicity_lab.trimmed_partition_diagnostic import run_trimmed_partition_diagnostic


def test_trimmed_partition_diagnostic_builds_expected_signatures(tmp_path: Path) -> None:
    ratio_dir = tmp_path / "data" / "ratio_anchor_study" / "ratio-run"
    ratio_dir.mkdir(parents=True)
    pocket_dir = tmp_path / "data" / "two_row_pocket_map" / "pocket-run"
    pocket_dir.mkdir(parents=True)

    ratio_payload = {
        "run_id": "ratio-run",
        "points": [
            {
                "label": "neighbor_5_5",
                "bucket": "same_weight_neighbor",
                "n": 3,
                "N": 5,
                "degree": 2,
                "k": 2,
                "partition": [10, 10],
                "determinant_mass": 0,
                "permanent_mass": 1,
                "ratio": 2.0,
                "witness_present": True,
            },
            {
                "label": "neighbor_5_5",
                "bucket": "same_weight_neighbor",
                "n": 3,
                "N": 5,
                "degree": 2,
                "k": 3,
                "partition": [15, 15],
                "determinant_mass": 0,
                "permanent_mass": 1,
                "ratio": 2.0,
                "witness_present": True,
            },
        ],
    }
    (ratio_dir / "ratio_anchor_study.json").write_text(json.dumps(ratio_payload), encoding="utf-8")

    pocket_payload = {
        "run_id": "pocket-run",
        "summary": [
            {
                "regime": "n4_N6",
                "n": 4,
                "N": 6,
                "degree": 2,
                "base_partition": [11, 1],
                "ratio_k1": 1.0,
                "ratio_k2": 2.0,
                "ratio_k3": 2.0,
                "det_k1": 0,
                "det_k2": 0,
                "det_k3": 0,
                "perm_k1": 0,
                "perm_k2": 1,
                "perm_k3": 1,
                "signal_type": "type_a_clean_gap",
                "pocket_class": "emergence_persistent",
            }
        ],
    }
    (pocket_dir / "two_row_pocket_map.json").write_text(json.dumps(pocket_payload), encoding="utf-8")

    results = run_trimmed_partition_diagnostic(tmp_path)

    assert results["summary"]
    report_path = tmp_path / "reports" / "trimmed_partition_diagnostic.md"
    assert report_path.exists()
    report_text = report_path.read_text(encoding="utf-8")
    assert "(5, 1)" in report_text
    assert "(7, 1)" in report_text
    assert "core_lift_codim" in report_text
    assert "(4, 0)" in report_text
