# GCT Multiplicity Lab

Open-source experiment infrastructure for geometric complexity theory, focused on computational witness testing around `permanent vs determinant`.

This repo is not a proof engine. It is a reproducible research lab for:

- testing multiple witness formulations,
- running exact and proxy scans,
- mapping regime-dependent pockets,
- staging long exact runs safely,
- and turning experimental math results into inspectable artifacts.

## Current State

The project has moved well past a toy scaffold.

It currently supports:

- multiple witness modes, including `ratio_growth`,
- exact Sage/Symmetrica-backed determinant and permanent signals,
- regime scans and two-row pocket maps,
- hook-core fiber sweeps,
- a strict local runner with logs/manifests/results,
- a local control panel,
- Discord notifications for finished/failed runner jobs,
- and Markdown/JSON artifacts that are easy to hand off to other AIs or collaborators.

The strongest current research signal is:

- `ratio_growth` is the first witness mode with real life,
- `Type A` and `Type B` behavior separate cleanly,
- the signal is regime-dependent,
- and in `n=5, N=7, d=2` the balanced endpoint `(7,7)` revives `Type A` at `k=2`.

This is still an active research codebase. The math picture is changing as new exact runs land.

## Quickstart

```bash
git clone https://github.com/aeon0199/gct-multiplicity-lab.git
cd gct-multiplicity-lab
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest
```

Basic baseline run:

```bash
gct-gap scan --config configs/tiny_scan.toml
gct-gap report
```

## Sage Environment

Exact work uses SageMath + Symmetrica.

Example:

```bash
conda activate gct-sage
sage --version
gct-gap backend-status
```

Exact witness-mode smoke scans:

```bash
gct-gap scan --config configs/witness_legacy_small.toml
gct-gap scan --config configs/witness_fixed_degree_small.toml
gct-gap scan --config configs/witness_degree_coupled_small.toml
gct-gap scan --config configs/witness_ratio_small.toml
gct-gap scan --config configs/witness_no_padding_small.toml
```

## Main Workflows

### Witness Explorer

The lab now treats witness semantics as a first-class object.

Supported witness modes:

- `legacy_partition_stretch`
- `degree_coupled_stretch`
- `fixed_degree`
- `ratio_growth`
- `no_padding_control`

The current live mode is usually `ratio_growth`.

Important note:
- `ratio_growth` is treated as an emergence-first witness.
- In practice that means `k=2` is the front door and `k=3` is the next persistence check.

Useful commands:

```bash
gct-gap describe-config --config configs/witness_ratio_small.toml
gct-gap ratio-anchor-study
gct-gap pocket-map
gct-gap trimmed-diagnostic
```

### Two-Row Pocket Mapping

This is the main way we study regime-dependent signal geometry.

```bash
gct-gap pocket-map
```

Scoped pocket map:

```bash
gct-gap pocket-map --n-size 4 --ambient-n 6 --degrees 2
```

### Hook-Core Fiber Sweep

For codimension-2 hook-core studies, the repo now supports a staged fiber sweep.

It:

- screens the full lift fiber at `k=1,2`,
- promotes only real `k=2` survivors,
- then pushes those survivors to `k=3+`.

Example:

```bash
gct-gap fiber-sweep --n-size 5 --ambient-n 7 --degree 2
```

This was added specifically to avoid wasting hours on dead lifts before seeing the rest of the fiber.

## Strict Runner

For long exact runs, use the built-in runner instead of babysitting one-off commands.

Features:

- immutable job manifests,
- queued / running / finished / failed states,
- per-attempt logs,
- result files,
- simple dashboard/control panel,
- and Discord notifications.

Queue and run a scan:

```bash
gct-gap runner submit-scan --config configs/tiny_scan.toml --mode strict --python-bin "$(which python)"
gct-gap runner run-next
```

Run immediately with live output:

```bash
gct-gap runner start-scan --config configs/tiny_scan.toml --python-bin .venv/bin/python
gct-gap runner start-pocket-map --python-bin /Users/joshmalone/miniforge3/envs/gct-sage/bin/python
gct-gap runner start-fiber-sweep --python-bin /Users/joshmalone/miniforge3/envs/gct-sage/bin/python --n-size 5 --ambient-n 7 --degree 2
```

List jobs:

```bash
gct-gap runner list
```

Render the static dashboard:

```bash
gct-gap runner dashboard
```

Run the local control panel:

```bash
gct-gap runner control-panel
```

Runner artifacts land under:

- `data/runner/jobs/<job_id>/manifest.json`
- `data/runner/jobs/<job_id>/attempt-<n>.log`
- `data/runner/jobs/<job_id>/attempt-<n>-result.json`
- `reports/runner_dashboard.html`

## Discord Notifications

The runner can post finish/fail notifications to Discord via webhook.

The webhook is loaded from either:

- env var: `GCT_DISCORD_WEBHOOK_URL`
- or local file: `data/runner/discord_webhook_url.txt`

The webhook file is local-only and should not be committed.

## Project Layout

```text
src/gct_multiplicity_lab/
  backends/
  cli.py
  runner.py
  control_panel.py
  witness_modes.py
  ratio_anchor_study.py
  pocket_map.py
  fiber_sweep.py
  prediction_study.py
  trimmed_partition_diagnostic.py
  candidate_generator.py
  stretch_ray_runner.py
  rank_candidates.py
  reporting.py
  storage.py
configs/
docs/
output/jupyter-notebook/
```

## Exact vs Proxy

### Exact today

- partition generation and stretch bookkeeping,
- witness-mode selection,
- exact determinant-side ordinary and symmetric rectangular coefficients,
- exact permanent-side plethysm coefficients,
- ratio-anchor studies,
- pocket maps,
- trimmed diagnostics,
- hook-core fiber sweeps,
- runner manifests/logs/results.

### Proxy / heuristic today

- some ranking layers used for broader scans,
- some closure interpretation layers,
- and some of the early candidate-family benchmarking logic.

### Still expensive

The hardest exact bottleneck is still determinant-side work at higher stretch, especially `k=3`.
The staged sweep logic exists because single hard exact calls can otherwise dominate an entire run.

## Current Research Notes

Useful notes in `docs/`:

- [build-spec.md](docs/build-spec.md)
- [ratio_growth_emergence_update.md](docs/ratio_growth_emergence_update.md)
- [two_row_pocket_map_initial_findings.md](docs/two_row_pocket_map_initial_findings.md)
- [witness_targeted_diagnostic.md](docs/witness_targeted_diagnostic.md)
- [stretch_gate_negative_conjecture.md](docs/stretch_gate_negative_conjecture.md)
- [shareable_ai_handoff.md](docs/shareable_ai_handoff.md)

## Development

Run focused tests:

```bash
pytest -q
```

If you are working on the runner or fiber sweep specifically:

```bash
pytest -q tests/test_runner.py tests/test_control_panel.py tests/test_fiber_sweep.py
```

## Honest Status

This project is best understood as:

- real research infrastructure,
- a reproducible experiment lab,
- and an active witness-discovery codebase.

It is not yet a theorem or proof system.

That is intentional. The goal is to make difficult mathematical experimentation open, inspectable, and extensible rather than trapped in one-off scripts or private notes.
