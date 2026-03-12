# GCT Multiplicity Lab - Shareable AI Handoff

Date: March 11, 2026

## Best current summary

The project pivoted from a binary witness search to a witness-explorer setup.

The first witness mode with real life in the small exact regime is:

- `ratio_growth`

That witness now appears to be:

- emergence-first, not persistence-first
- so for `ratio_growth`, the right front door is `k = 2`, not `k = 1`

## Strongest exact result so far

In the regime:

- `n = 3`
- `N = 5`
- `degree = 2`

there is a real two-row `ratio_growth` pocket.

Live points:

- `(9,1)`
- `(7,3)`
- `(6,4)`
- `(5,5)`

Flat / outside-pocket point:

- `(8,2)`

## Exact raw values

### `(6,4)`

- `k = 1`: determinant mass `0`, permanent mass `1`, ratio `2.0`
- `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
- `k = 3`: determinant mass `3`, permanent mass `4`, ratio `1.25`

### `(7,3)`

- `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
- `k = 2`: determinant mass `1`, permanent mass `2`, ratio `1.5`
- `k = 3`: determinant mass `2`, permanent mass `3`, ratio `1.333`

### `(5,5)`

- `k = 1`: determinant mass `0`, permanent mass `0`, ratio `1.0`
- `k = 2`: determinant mass `0`, permanent mass `1`, ratio `2.0`
- `k = 3`: determinant mass `0`, permanent mass `1`, ratio `2.0`

### Negative controls

`(6,6)`:
- `k = 1`: ratio `2.0`
- `k = 2`: determinant mass `2`, permanent mass `2`, ratio `1.0`

`(6,4,2)`:
- `k = 1`: ratio `2.0`
- `k = 2`: determinant mass `21`, permanent mass `4`, ratio `0.227`

## Cross-regime first read

In the new regime:

- `n = 4`
- `N = 6`
- `degree = 1`

the first live two-row point is:

- `(3,3)`

with:

- `k = 1`: ratio `1.0`
- `k = 2`: ratio `2.0`
- `k = 3`: ratio `2.0`

while:

- `(5,1)` is flat
- `(4,2)` is flat

This suggests the signal may be a regime-dependent pocket, not a simple shape-scaling law.

## Current interpretation

- `ratio_growth` is the first witness mode that survives first contact
- the local signal is real
- direct analog scaling like `(7,5)` was too naive
- the better framing is now:
  - find the favorable two-row pocket inside a regime
  - then see how the pocket location changes across regimes

## Repo state

The repo now includes:

- witness-explorer modes
- `ratio_growth` as a `k = 2` front-door witness
- a ratio-anchor study
- a two-row pocket mapper
- a strict external experiment runner with queue, logs, results, and dashboard

## Best source files to share

If another AI needs the detailed source material, these are the best files:

- `docs/ratio_growth_emergence_update.md`
- `docs/two_row_pocket_map_initial_findings.md`
- `reports/ratio_anchor_study.md`
- `src/gct_multiplicity_lab/witness_modes.py`
- `src/gct_multiplicity_lab/pocket_map.py`
- `src/gct_multiplicity_lab/runner.py`

## Short version

The project finally found a witness mode with real signal: `ratio_growth`.
It appears to be emergence-first rather than persistence-first.
In `n=3, N=5, degree=2`, there is a genuine two-row pocket at `(9,1), (7,3), (6,4), (5,5)`.
In `n=4, N=6, degree=1`, the live point shifts to `(3,3)`.
So the current best hypothesis is that the signal is regime-pocketed rather than globally shape-scaled.
