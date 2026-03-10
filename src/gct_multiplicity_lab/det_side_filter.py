from __future__ import annotations

from .backends.base import DeterminantBackend
from .backends.sage_stub import SageDeterminantBackend
from .backends.structural_proxy import StructuralDeterminantBackend
from .models import Candidate, DeterminantSignal


def build_det_backend(name: str) -> DeterminantBackend:
    if name == "structural-proxy":
        return StructuralDeterminantBackend()
    if name == "sage-exact":
        return SageDeterminantBackend()
    raise ValueError(f"Unknown determinant backend: {name}")


def evaluate_det_side(candidate: Candidate, backend: DeterminantBackend) -> DeterminantSignal:
    return backend.evaluate(candidate)
