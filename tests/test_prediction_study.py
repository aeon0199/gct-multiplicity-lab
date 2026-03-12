from pathlib import Path

from gct_multiplicity_lab.prediction_study import prediction_targets, run_prediction_study
from gct_multiplicity_lab.runner import build_prediction_study_command


def test_prediction_targets_match_hook_and_near_hook_hypothesis() -> None:
    targets = prediction_targets(n=5, N=7, degree=2)
    by_label = {target.label: target for target in targets}

    assert by_label["type_a_hook"].core_signature == (9, 1)
    assert by_label["type_a_hook"].base_partition == (13, 1)
    assert by_label["type_b_near_hook"].core_signature == (8, 2)
    assert by_label["type_b_near_hook"].base_partition == (12, 2)
    assert by_label["type_b_balanced"].core_signature == (5, 5)
    assert by_label["type_b_balanced"].base_partition == (9, 5)


def test_build_prediction_study_command_carries_scope() -> None:
    command, metadata, name = build_prediction_study_command(
        python_bin="python",
        n=5,
        N=7,
        degree=2,
    )

    assert command[-6:] == ["--n-size", "5", "--ambient-n", "7", "--degree", "2"]
    assert metadata["scope_n"] == 5
    assert metadata["scope_N"] == 7
    assert metadata["scope_degree"] == 2
    assert name == "prediction-study:n5-N7-d2"


def test_prediction_study_runs_with_proxy_backend(tmp_path: Path) -> None:
    results = run_prediction_study(
        root=tmp_path,
        n=5,
        N=7,
        degree=2,
        det_backend_name="structural-proxy",
        perm_backend_name="structural-proxy",
    )

    assert len(results["targets"]) == 3
    assert len(results["rows"]) == 9
    assert len(results["target_summaries"]) == 3
    report_path = tmp_path / "reports" / "prediction_study.md"
    assert report_path.exists()
    report_text = report_path.read_text(encoding="utf-8")
    assert "(9, 1)" in report_text
    assert "actual_signal_type" in report_text
