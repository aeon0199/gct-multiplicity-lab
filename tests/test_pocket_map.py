from pathlib import Path

from gct_multiplicity_lab.pocket_map import run_two_row_pocket_map, scoped_pocket_slices
from gct_multiplicity_lab.runner import build_scoped_pocket_map_command


def test_scoped_pocket_slices_builds_single_slice() -> None:
    slices = scoped_pocket_slices(n=4, N=6, degrees=(2,))

    assert len(slices) == 1
    assert slices[0].label == "n4_N6"
    assert slices[0].n == 4
    assert slices[0].N == 6
    assert slices[0].degree_values == (2,)


def test_build_scoped_pocket_map_command_includes_scope() -> None:
    command, metadata, name = build_scoped_pocket_map_command(
        python_bin="python",
        n=4,
        N=6,
        degrees=(2,),
    )

    assert "--n-size" in command
    assert "--ambient-n" in command
    assert "--degrees" in command
    assert metadata["scope_n"] == 4
    assert metadata["scope_N"] == 6
    assert metadata["scope_degrees"] == [2]
    assert name == "pocket-map:n4-N6-d2"


def test_scoped_pocket_map_marks_signal_types(tmp_path: Path) -> None:
    results = run_two_row_pocket_map(
        root=tmp_path,
        det_backend_name="structural-proxy",
        perm_backend_name="structural-proxy",
        slice_specs=scoped_pocket_slices(n=4, N=6, degrees=(2,)),
        max_workers=2,
    )

    assert results["summary"]
    assert all(row["n"] == 4 for row in results["summary"])
    assert all(row["N"] == 6 for row in results["summary"])
    assert all(row["degree"] == 2 for row in results["summary"])
    assert all("signal_type" in row for row in results["summary"])
    partial_path = tmp_path / "data" / "two_row_pocket_map" / results["run_id"] / "two_row_pocket_map.partial.json"
    assert partial_path.exists()
