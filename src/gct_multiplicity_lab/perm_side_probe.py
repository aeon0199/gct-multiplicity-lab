from __future__ import annotations

from .backends.base import PermanentBackend
from .backends.sage_stub import SagePermanentBackend
from .backends.structural_proxy import StructuralPermanentBackend
from .models import Candidate, PermanentSignal


def build_perm_backend(name: str) -> PermanentBackend:
    if name == "structural-proxy":
        return StructuralPermanentBackend()
    if name == "sage-exact":
        return SagePermanentBackend()
    raise ValueError(f"Unknown permanent backend: {name}")


def evaluate_perm_side(candidate: Candidate, backend: PermanentBackend) -> PermanentSignal:
    return backend.evaluate(candidate)
