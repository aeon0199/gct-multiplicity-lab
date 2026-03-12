# Witness Targeted Diagnostic

Date: March 11, 2026

This note summarizes the first targeted exact comparison of the new witness modes on the three key candidate families:

- `n3-N5-d2-6_4`
- `n3-N6-d2-6_6`
- `n3-N6-d2-6_4_2`

The comparison used exact Sage-backed determinant and permanent signals and focused on `k = 1, 2`.

## Baseline scans on the reduced diagnostic slice

Exact reduced-slice scans were run for:

- `legacy_partition_stretch`
  - run: `20260311T060546258539Z`
  - report: `reports/witness_legacy_diag_small.md`
- `fixed_degree`
  - run: `20260311T060546258385Z`
  - report: `reports/witness_fixed_degree_diag_small.md`

Result:

- both modes still hit the `k = 2` wall on the reduced diagnostic slice;
- the top three families remain:
  - `(6, 6)`
  - `(6, 4)`
  - `(6, 4, 2)`
- all three have `witness_present_k1 = True` and `witness_present_k2 = False`.

So the stricter fixed-degree witness did not, by itself, produce a `k = 2` survivor.

## Targeted exact comparison

### `degree_coupled_stretch`

At `k = 1`, all three candidates realize a binary gap:

- determinant mass `0`
- permanent mass `1`
- witness present `True`

At `k = 2`, all three lose the binary gap because determinant mass turns on:

- `(6, 4)`:
  - determinant mass `1`
  - permanent mass `2`
  - witness present `False`
- `(6, 6)`:
  - determinant mass `2`
  - permanent mass `2`
  - witness present `False`
- `(6, 4, 2)`:
  - determinant mass `21`
  - permanent mass `4`
  - witness present `False`

Interpretation:

- the autopsy-style degree-coupled witness does change the semantics in a real way;
- but on these key candidates it still does not preserve a binary gap to `k = 2`.

### `ratio_growth`

At `k = 1`, all three candidates are favorable:

- ratio value `2.0`
- witness present `True`

At `k = 2`:

- `(6, 4)`:
  - determinant mass `1`
  - permanent mass `2`
  - ratio `1.5`
  - witness present `True`
- `(6, 6)`:
  - determinant mass `2`
  - permanent mass `2`
  - ratio `1.0`
  - witness present `False`
- `(6, 4, 2)`:
  - determinant mass `21`
  - permanent mass `4`
  - ratio `0.227`
  - witness present `False`

Interpretation:

- the ratio witness is the first new witness mode that keeps a `k = 2` survivor alive among the core candidate families;
- the survivor is `(6, 4)`;
- the other two key candidates still fail.

### `no_padding_control`

At `k = 1`:

- `(6, 4)` and `(6, 6)` still show a binary gap;
- `(6, 4, 2)` already fails because the ambient permanent mass is `0`.

At `k = 2`, all three fail:

- `(6, 4)`:
  - determinant mass `1`
  - permanent mass `2`
  - witness present `False`
- `(6, 6)`:
  - determinant mass `2`
  - permanent mass `2`
  - witness present `False`
- `(6, 4, 2)`:
  - determinant mass `21`
  - permanent mass `4`
  - witness present `False`

Interpretation:

- removing padding does not rescue the binary witness at `k = 2` for these families;
- this suggests padding is not the whole story.

## Current read

The targeted diagnostic says:

- `legacy_partition_stretch`: fails at `k = 2`
- `fixed_degree`: fails at `k = 2`
- `degree_coupled_stretch`: fails at `k = 2`
- `no_padding_control`: fails at `k = 2`
- `ratio_growth`: keeps `(6, 4)` alive at `k = 2`

That makes `ratio_growth` the most interesting witness mode in the current small exact regime.

## Practical next move

The best next experiment is:

1. run a reduced exact scan under `ratio_growth`,
2. rank by the ratio witness rather than only the binary gap,
3. see whether `(6, 4)` is a one-off or the first member of a real family of `k = 2` survivors.
