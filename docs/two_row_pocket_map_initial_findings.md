# Two-Row Pocket Map Initial Findings

Date: March 11, 2026

This note records the first staged exact results from the new two-row pocket mapper under the `ratio_growth` witness with a `k=2` front door.

## Confirmed exact pocket data

### Regime `n = 3, N = 5`

#### Degree `1` (weight `5`)

- `(4, 1)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `1.0`
  - outside pocket

- `(3, 2)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `2.0`
  - `k = 3`: ratio `1.0`
  - emergence at `k = 2`, but not persistent

#### Degree `2` (weight `10`)

- `(9, 1)`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `0`, permanent mass `1`, ratio `2.0`
  - `k = 3`: determinant mass `0`, permanent mass `1`, ratio `2.0`

- `(8, 2)`
  - `k = 1`: determinant mass `1`, permanent mass `1`, ratio `1.0`
  - `k = 2`: determinant mass `2`, permanent mass `2`, ratio `1.0`

- `(7, 3)`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
  - `k = 3`: determinant mass `2`, permanent mass `3`, ratio `1.333`

- `(6, 4)`
  - `k = 1`: determinant mass `0`, permanent mass `1`, ratio `2.0`
  - `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
  - `k = 3`: determinant mass `3`, permanent mass `4`, ratio `1.25`

- `(5, 5)`
  - `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
  - `k = 2`: determinant mass `0`, permanent mass `1`, ratio `2.0`
  - `k = 3`: determinant mass `0`, permanent mass `1`, ratio `2.0`

Interpretation:
- the weight-`10` two-row pocket is real;
- live points are `(9,1)`, `(7,3)`, `(6,4)`, `(5,5)`;
- `(8,2)` is flat and sits outside the pocket.

#### Degree `3` (weight `15`)

Partial exact read:
- `(14, 1)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `1.0`
  - outside pocket

The full weight-`15` sweep was not completed in this pass because the exact runtime grows sharply.

### Regime `n = 4, N = 6`

#### Degree `1` (weight `6`)

- `(5, 1)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `1.0`

- `(4, 2)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `1.0`

- `(3, 3)`
  - `k = 1`: ratio `1.0`
  - `k = 2`: ratio `2.0`
  - `k = 3`: ratio `2.0`

Interpretation:
- the new regime also has a live two-row point,
- but it appears in a different location: the balanced partition `(3,3)`.

#### Degree `2` (weight `12`)

The full exact sweep was not completed in this pass because the weight-`12` slice becomes expensive quickly.

## Working interpretation

- The local `ratio_growth` signal is real.
- The favorable region is not explained by first-row/body ratio alone.
- Direct shape analogs across regimes are too naive.
- The more promising picture is regime-dependent pocket location:
  - `n = 3, N = 5, degree = 2` has a broad weight-`10` pocket,
  - `n = 4, N = 6, degree = 1` shows a new balanced live point at `(3,3)`.

## Repo state

The pocket mapper now exists in code:
- `src/gct_multiplicity_lab/pocket_map.py`
- CLI entrypoint: `gct-gap pocket-map`

`ratio_growth` is now treated as a witness-specific `k=2` front-door mode in:
- `src/gct_multiplicity_lab/witness_modes.py`
- `src/gct_multiplicity_lab/rank_candidates.py`
- `src/gct_multiplicity_lab/adversarial_closure_arena.py`
