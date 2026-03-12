from pathlib import Path

from gct_multiplicity_lab.backends import sage_stub
from gct_multiplicity_lab.models import Candidate, SearchSlice


def test_sage_signal_cache_reuses_previous_result(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sage_stub, "_prepare_sage_environment", lambda: (Path("/tmp/fake-sage"), {}))
    monkeypatch.setattr(sage_stub, "_current_process_has_sage", lambda: False)

    calls = {"count": 0}

    def fake_external(mode: str, candidate: Candidate) -> dict[str, object]:
        calls["count"] += 1
        return {"suppression_score": 12.3, "details": {"mode": mode, "partition": list(candidate.partition)}}

    monkeypatch.setattr(sage_stub, "_run_external_sage", fake_external)

    candidate = Candidate(
        search_slice=SearchSlice(n=4, N=6, degree=2),
        family="test",
        partition=(11, 1),
        features={"padding_gap": 2.0},
    )

    first = sage_stub._compute_signal("determinant", candidate)
    second = sage_stub._compute_signal("determinant", candidate)

    assert first == second
    assert calls["count"] == 1
    cache_root = tmp_path / "data" / "exact_cache" / "determinant"
    assert cache_root.exists()
    assert any(cache_root.iterdir())
