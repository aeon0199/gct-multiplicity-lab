# Stretch-Gate Negative Conjecture

## Status

Working memo based on:

- source scan run: `20260310T023325959000Z`
- gated arena run: `arena-20260310T031832200941Z`

## Core observation

The current top family class produced orbit/HWV candidate-gap signal at `k = 1`, but all top three families lost the permanent-side orbit witness at `k = 2` before closure probes were allowed to run.

That means the dominant failure mode is:

`loss of permanent-side witness under small stretch`

not:

`determinant-side suppression failure`

and not:

`closure probe failure after asymptotic survival`

## Evidence snapshot

Top gated families:

1. `n3-N5-d2-6_4`
2. `n3-N6-d2-6_6`
3. `n3-N6-d2-6_4_2`

Shared profile:

- `stretch_witness_status = failed_at_k2`
- `probe_failure_status = not_run_due_to_stretch_gate`
- `failure_signature = died-under-stretch`
- `arena_class = filtered-out`
- `decision_hint = redesign_generator_for_k2_survival`

Interpretation:

- each family has local orbit/HWV signal at `k = 1`,
- none keeps that witness alive at `k = 2`,
- therefore none currently qualifies as a closure-arena theorem target.

## Working conjecture

The current generated long-first-row / small-body family class tends to produce `k = 1` orbit/HWV gaps that are non-persistent under small stretching, with closure probes serving mainly as secondary confirmation of fragility rather than the primary cause of failure.

## Stronger version

For the present generator bias, the observed multiplicity-gap signal appears to be driven by finite-size combinatorial accidents rather than a stretch-persistent asymptotic mechanism.

## What this does and does not claim

This memo does claim:

- the current top family class is a poor asymptotic target in the tested regime,
- stretch persistence should be treated as a first-class gate,
- generator redesign should optimize for `k = 2` survival before closure robustness.

This memo does not claim:

- a theorem about all long-first-row families,
- a theorem about all GCT multiplicity-obstruction routes,
- that closure effects are irrelevant.

## Next practical implications

1. Require permanent-side orbit/HWV witness survival at `k = 2` before closure attack.
2. Separate `died-under-stretch` from `failed-under-probe` everywhere in reports.
3. Redesign the generator toward self-similar, stretch-persistent family structure.
4. Re-run the arena only on families that pass the stretch gate.
