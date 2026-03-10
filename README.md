# GCT Multiplicity Lab

This project is a research scaffold for the experiment you described:

- generate structured partition families,
- scan for determinant-side suppression,
- probe padded-permanent-side positivity surrogates,
- stretch promising partitions along rays,
- store everything in DuckDB,
- rank candidate families and plot the gap signal.

Milestone 1 is intentionally honest:

- the pipeline is runnable today in pure Python,
- determinant and permanent scores are structural proxies,
- Sage/Symmetrica hooks are already carved out for exact coefficient engines later.

## Project layout

```text
src/gct_multiplicity_lab/
  backends/
  candidate_generator.py
  det_side_filter.py
  perm_side_probe.py
  stretch_ray_runner.py
  rank_candidates.py
  reporting.py
  storage.py
  cli.py
configs/
  tiny_scan.toml
docs/
  build-spec.md
output/jupyter-notebook/
  report_notebook.ipynb
```

## Quickstart

```bash
cd /Users/joshmalone/Code/projects/gct-multiplicity-lab
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
gct-gap scan --config configs/tiny_scan.toml
gct-gap report
pytest
```

## Sage Environment

SageMath and Symmetrica are installed in a dedicated conda-forge environment:

```bash
source /Users/joshmalone/miniforge3/etc/profile.d/conda.sh
mamba activate gct-sage
sage --version
gct-gap backend-status
```

Notebook support is also registered under the Jupyter kernel name `gct-sage` with display name `SageMath (gct-sage)`.

An exact-backend smoke config is included:

```bash
gct-gap scan --config configs/sage_exact_small.toml
```

The new HWV / Orbit / Closure scaffold can be exercised with:

```bash
gct-gap scan --config configs/hwv_closure_small.toml
gct-gap hwv-report --config configs/hwv_closure_small.toml
gct-gap closure-report --config configs/hwv_closure_small.toml
gct-gap arena --config configs/hwv_closure_small.toml --top-families 3 --stretch-factors 1,2,3
gct-gap arena-report --config configs/hwv_closure_small.toml
gct-gap scan --config configs/stretch_persistent_small.toml
gct-gap scan --config configs/ultra_thin_small.toml
```

Arena runs now also emit:

- config-hashed manifests under `data/manifests/`,
- Observer-style event logs under `data/arena/<arena_run_id>/events.json`,
- per-family autopsies under `data/arena/<arena_run_id>/*-autopsy.md`,
- control-family calibration artifacts under `data/arena/<arena_run_id>/probe_calibration.json`.

That scan now uses orbit-first ranking:

- `rank_score`: primary orbit / HWV / closure-aware ranking
- `stretch_rank_score`: front-door stretch-survival score centered on `k=1`, `k=2`, `k=3`, first failure depth, and degradation slope
- `coefficient_rank_score`: legacy coefficient-heavy signal
- `orbit_rank_score`: status-aware orbit-first score used to push `candidate_gap` cases to the top

The stretch-persistent search config mixes:

- legacy local-winner benchmark families,
- new stretch-persistent generator families with paired / repeated tail structure,
- generator benchmark comparison tables so new families are measured against the old `k=1` mirage class.

The ultra-thin search config adds:

- `ultra_thin_pairs`
- `ultra_thin_quads`
- `ultra_thin_even_mini`

Those families are tagged as `target::ultra_thin_bounded_body` and scored with the same stretch-first front door.

## What is exact vs proxy right now

- Exact today:
  - partition-family generation,
  - stretch-ray bookkeeping,
  - DuckDB persistence,
  - ranking and plotting,
  - determinant-side ordinary and symmetric rectangular coefficients,
  - permanent-side exact plethysm coefficients for ambient and padding-trimmed partitions,
  - highest-weight candidate labeling,
  - orbit-side nonvanishing bookkeeping,
  - structured closure bookkeeping with localization status, boundary risk, and closure lower-bound evidence labels,
  - provenance fields (`method`, `basis`, `rigor`) for every closure-facing summary,
  - stored closure subtests in DuckDB plus JSON artifacts under `data/closure_subtests/<run_id>/`,
  - a first real closure-facing subtest: `first_row_collapse_boundary_probe_v1`, which stress-tests orbit witnesses on nearby first-row-collapse degenerations.
  - a stretch-first arena gate that requires witness survival through `k = 2` before closure probes run,
  - an adversarial closure arena that attacks only stretch-alive families with `first_row_collapse_boundary_probe_v1` and `body_diffusion_probe_v1` across small stretch values,
  - a control bench with negative and synthetic sanity controls,
  - per-probe calibration summaries that record kill/survival rates across targets and controls,
  - event-log reconstruction for arena runs,
  - family lineage metadata, witness trajectories, `k_first_failure`, `failure_cause`, and autopsy reports.
- Proxy today:
  - the final suppression and positivity scores used for ranking orbit-gap candidates.
  - the interpretation of closure carryover from those subtests; this is still heuristic-experimental, not a theorem about orbit closures.
- Planned next:
  - stronger determinant-side rectangular symmetric Kronecker routines beyond the current small exact engine,
  - higher-weight and invariant probes on the padded-permanent side.

The current negative structural memo for the present generator bias is:

- [docs/stretch_gate_negative_conjecture.md](/Users/joshmalone/Code/projects/gct-multiplicity-lab/docs/stretch_gate_negative_conjecture.md)

## Sage milestone plan

When SageMath is installed, wire the backends listed in [docs/build-spec.md](/Users/joshmalone/Code/projects/gct-multiplicity-lab/docs/build-spec.md) into:

- `gct_multiplicity_lab/backends/sage_stub.py`
- `gct_multiplicity_lab/det_side_filter.py`
- `gct_multiplicity_lab/perm_side_probe.py`

The CLI and storage layer are already built to accept backend swaps without changing the rest of the pipeline.
