# Ratio Growth Emergence Update

Date: March 11, 2026

This note records the first exact evidence that `ratio_growth` behaves as an emergence-first witness in the small exact regime.

## Key exact results

Search slice:
- `n = 3`
- `N = 5`
- `degree = 2`
- witness mode: `ratio_growth`

Anchor:
- `(6, 4)`
  - `k = 1`: determinant mass `0`, permanent mass `1`, ratio `2.0`
  - `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
  - `k = 3`: determinant mass `3`, permanent mass `4`, ratio `1.25`

Same-weight neighbors:
- `(7, 3)`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
  - `k = 3`: determinant mass `2`, permanent mass `3`, ratio `1.333`

- `(5, 5)`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `0`, permanent mass `1`, ratio `2.0`
  - `k = 3`: determinant mass `0`, permanent mass `1`, ratio `2.0`

Negative controls:
- `(6, 6)`
  - `k = 1`: ratio `2.0`
  - `k = 2`: determinant mass `2`, permanent mass `2`, ratio `1.0`

- `(6, 4, 2)`
  - `k = 1`: ratio `2.0`
  - `k = 2`: determinant mass `21`, permanent mass `4`, ratio `0.227`

Larger analog:
- `(7, 5)` in `n = 3, N = 6, degree = 2`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `2`, permanent mass `2`, ratio `1.0`

## Interpretation

- `ratio_growth` is no longer best understood as a persistence-first witness.
- `(7, 3)` and `(5, 5)` are exact emergence-at-`k=2` examples.
- `(6, 4)` remains the strongest anchor because it also stays favorable at `k=3`.
- The current evidence supports a local two-row family pocket at weight `10`.
- The larger analog `(7, 5)` stays flat, so there is not yet evidence of a scaling law.

## Search-policy change

The repo now treats `ratio_growth` as a witness-specific `k=2` front-door mode:
- ranking rewards `k=2` survival first and `k=3` second,
- `k=1` is no longer required for `ratio_growth`,
- arena gating now uses witness-specific front-door logic instead of a universal `k=1` gate.
