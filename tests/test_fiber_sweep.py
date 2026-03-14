from pathlib import Path

from gct_multiplicity_lab.fiber_sweep import hook_fiber_lifts, run_fiber_sweep
from gct_multiplicity_lab.runner import build_fiber_sweep_command


def test_hook_fiber_lifts_enumerates_full_codim_two_row_fiber() -> None:
    lifts = hook_fiber_lifts(n=5, N=7, degree=2)
    base_partitions = [lift.base_partition for lift in lifts]
    lift_profiles = [lift.lift_profile for lift in lifts]

    assert base_partitions == [(13, 1), (12, 2), (11, 3), (10, 4), (9, 5)]
    assert lift_profiles == [(4, 0), (3, 1), (2, 2), (1, 3), (0, 4)]


def test_build_fiber_sweep_command_carries_scope() -> None:
    command, metadata, name = build_fiber_sweep_command(
        python_bin="python",
        n=5,
        N=7,
        degree=2,
    )

    assert "--n-size" in command
    assert "--ambient-n" in command
    assert "--degree" in command
    assert "1,2" in command
    assert "3,4,5" in command
    assert metadata["scope_n"] == 5
    assert metadata["scope_N"] == 7
    assert metadata["scope_degree"] == 2
    assert metadata["k_values"] == [1, 2]
    assert metadata["survivor_k_values"] == [3, 4, 5]
    assert name == "fiber-sweep:n5-N7-d2"


def test_fiber_sweep_runs_with_proxy_backend(tmp_path: Path) -> None:
    results = run_fiber_sweep(
        root=tmp_path,
        n=5,
        N=7,
        degree=2,
        det_backend_name="structural-proxy",
        perm_backend_name="structural-proxy",
        k_values=(1, 2, 3),
        survivor_k_values=(4,),
    )

    assert len(results["lift_summaries"]) == 5
    report_path = tmp_path / "reports" / "fiber_sweep.md"
    assert report_path.exists()
    report_text = report_path.read_text(encoding="utf-8")
    assert "(13, 1)" in report_text
    assert "(9, 5)" in report_text
