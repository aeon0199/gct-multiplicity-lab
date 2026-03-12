from __future__ import annotations

from ..models import Candidate, DeterminantSignal, PermanentSignal
from .base import DeterminantBackend, PermanentBackend


def _family_bonus(family_name: str, mapping: dict[str, float]) -> float:
    families = family_name.split("|")
    return max((mapping.get(name, 0.0) for name in families), default=0.0)


class StructuralDeterminantBackend(DeterminantBackend):
    name = "structural-proxy"
    exact = False

    def evaluate(self, candidate: Candidate) -> DeterminantSignal:
        features = candidate.features
        family_bonus = _family_bonus(
            candidate.family,
            {
                "hook_plus_block": 0.04,
                "fat_rows": 0.06,
                "long_first_row_rect_tail": 0.10,
            },
        )
        suppression = 100.0 * (
            0.42 * features["first_row_ratio"]
            + 0.28 * min(1.0, features["rectangle_distance"])
            + 0.18 * features["tail_flatness"]
            + 0.08 * min(
                1.0,
                max(0.0, features["padding_gap"])
                / max(1.0, float(candidate.search_slice.n)),
            )
            + family_bonus
        )
        suppression = round(min(99.0, suppression), 3)
        return DeterminantSignal(
            backend=self.name,
            exact=self.exact,
            suppression_score=suppression,
            details={
                "label": "structural suppression proxy",
                "witness_mode": candidate.witness_mode,
                "first_row_ratio": round(features["first_row_ratio"], 4),
                "rectangle_distance": round(features["rectangle_distance"], 4),
                "tail_flatness": round(features["tail_flatness"], 4),
                "padding_gap": int(features["padding_gap"]),
                "family_bonus": family_bonus,
            },
        )


class StructuralPermanentBackend(PermanentBackend):
    name = "structural-proxy"
    exact = False

    def evaluate(self, candidate: Candidate) -> PermanentSignal:
        features = candidate.features
        row_fit = 1.0 - min(1.0, features["row_pressure"])
        padding_fit = 1.0 - min(
            1.0,
            max(0.0, features["padding_gap"])
            / max(1.0, float(candidate.search_slice.N)),
        )
        family_bonus = _family_bonus(
            candidate.family,
            {
                "hook_plus_block": 0.05,
                "fat_rows": 0.07,
                "long_first_row_rect_tail": 0.09,
            },
        )
        positivity = 100.0 * (
            0.30 * features["tail_flatness"]
            + 0.26 * row_fit
            + 0.24 * features["first_row_ratio"]
            + 0.12 * padding_fit
            + 0.08 * family_bonus * 10.0
        )
        positivity = round(min(99.0, positivity), 3)
        return PermanentSignal(
            backend=self.name,
            exact=self.exact,
            positivity_score=positivity,
            details={
                "label": "positivity surrogate",
                "witness_mode": candidate.witness_mode,
                "first_row_ratio": round(features["first_row_ratio"], 4),
                "tail_flatness": round(features["tail_flatness"], 4),
                "row_fit": round(row_fit, 4),
                "padding_fit": round(padding_fit, 4),
                "family_bonus": family_bonus,
            },
        )
