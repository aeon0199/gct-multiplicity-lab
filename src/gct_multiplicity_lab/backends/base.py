from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Candidate, DeterminantSignal, PermanentSignal


class DeterminantBackend(ABC):
    name: str
    exact: bool = False

    @abstractmethod
    def evaluate(self, candidate: Candidate) -> DeterminantSignal:
        raise NotImplementedError


class PermanentBackend(ABC):
    name: str
    exact: bool = False

    @abstractmethod
    def evaluate(self, candidate: Candidate) -> PermanentSignal:
        raise NotImplementedError
