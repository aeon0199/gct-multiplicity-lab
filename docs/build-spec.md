# GCT Multiplicity Lab Build Spec

## Objective

Build a search engine for candidate multiplicity obstructions on padded permanent vs determinant:

1. generate structured partition families under degree and row constraints,
2. evaluate determinant-side suppression,
3. evaluate padded-permanent-side positivity surrogates,
4. stretch candidate partitions along rays `k lambda`,
5. store every result in DuckDB,
6. rank candidates and emit plots plus a notebook-friendly report.

## First runnable milestone

Milestone 1 is the version in this repo today:

- fully runnable on a plain Python machine,
- transparent about which scores are heuristics,
- organized so Sage exact routines can replace the proxies later without changing the CLI or storage schema.

This milestone is enough to:

- debug the search shape,
- validate storage and reporting,
- decide which partition families deserve more exact computation,
- hand off a stable interface for Sage/Symmetrica work.

## File-by-file contract

### `src/gct_multiplicity_lab/models.py`

- `SearchSlice`
  Encodes one `(n, N, degree)` search slice.
- `ScanConfig`
  Holds the top-level scan settings loaded from TOML.
- `Candidate`
  One partition candidate with derived shape features.
- `DeterminantSignal`
  Backend output for determinant-side suppression.
- `PermanentSignal`
  Backend output for padded-permanent-side positivity.
- `CandidateEvaluation`
  One stretch point for one candidate.
- `CandidateRanking`
  Aggregated score over a stretch ray.

### `src/gct_multiplicity_lab/partitions.py`

- partition normalization and text formatting,
- weight and row-count helpers,
- stretch operation `k lambda`,
- shape statistics:
  - first-row ratio,
  - tail flatness,
  - nearest-rectangle distance,
  - row pressure.

### `src/gct_multiplicity_lab/candidate_generator.py`

- `iter_search_slices(config)`
  Expands `n_values`, `N in [n, factor*n]`, and `degree_values`.
- `generate_candidates(search_slice, config)`
  Produces the structured partition families:
  - hook-plus-block,
  - fat two-row / three-row,
  - long-first-row + near-rectangle tail.

### `src/gct_multiplicity_lab/backends/base.py`

- abstract determinant backend,
- abstract permanent backend.

### `src/gct_multiplicity_lab/backends/structural_proxy.py`

- `StructuralDeterminantBackend`
  Cheap structural suppression score for the determinant side.
- `StructuralPermanentBackend`
  Cheap positivity surrogate for the padded-permanent side.

These are deliberately conservative labels. They are not disguised as exact multiplicities.

### `src/gct_multiplicity_lab/backends/sage_stub.py`

- Sage-backed exact coefficient backend entrypoint,
- explicit availability checks and external `sage` fallback,
- bridges to exact determinant and permanent coefficient routines.

### `src/gct_multiplicity_lab/backends/sage_runtime.py`

- in-process Sage/Symmetrica coefficient routines,
- ordinary rectangular Kronecker coefficients,
- symmetric rectangular Kronecker coefficients via the character formula,
- exact plethysm coefficients for ambient and padding-trimmed partitions.

### `src/gct_multiplicity_lab/backends/sage_runner.py`

- subprocess bridge used when the main Python environment is not the Sage environment,
- prints JSON so the regular CLI can still call the exact backend.

### `src/gct_multiplicity_lab/det_side_filter.py`

- backend factory for determinant-side evaluation,
- one stable function the rest of the project calls.

### `src/gct_multiplicity_lab/perm_side_probe.py`

- backend factory for permanent-side evaluation,
- one stable function the rest of the project calls.

### `src/gct_multiplicity_lab/stretch_ray_runner.py`

- evaluates each candidate at `lambda, 2 lambda, 3 lambda, ...`,
- attaches highest-weight / orbit / closure analysis to each stretch point,
- computes stretch-stability summaries:
  - mean gap,
  - minimum gap,
  - monotonicity ratio.

### `src/gct_multiplicity_lab/hwv_closure_lab.py`

- turns a partition candidate into a highest-weight label,
- classifies determinant-side orbit evidence,
- classifies permanent-side orbit evidence,
- records whether the case is an orbit-only signal or a closure-relevant candidate,
- stores boundary and localization warnings from day one.

### `src/gct_multiplicity_lab/rank_candidates.py`

- combines determinant suppression and permanent positivity into one gap score,
- aggregates stretch-ray evaluations into a ranked shortlist.

### `src/gct_multiplicity_lab/storage.py`

- creates DuckDB schema,
- stores runs, candidates, evaluations, and rankings,
- fetches the latest run and top-ranked candidates.

### `src/gct_multiplicity_lab/reporting.py`

- builds a ranked dataframe from DuckDB,
- writes a Markdown report,
- renders a gap-score plot.

### `src/gct_multiplicity_lab/cli.py`

- `scan`
  runs a full search,
- `report`
  renders report assets from the latest run,
- `hwv-report`
  prints the evaluation-level highest-weight / orbit / closure table,
- `describe-config`
  prints the active configuration,
- `backend-status`
  tells you which exact backends are actually available.

### `output/jupyter-notebook/report_notebook.ipynb`

- notebook for exploratory review of the latest DuckDB run,
- meant for inspection, reranking, and quick plotting.

## Sage / Symmetrica exact-backend milestone

When SageMath is available, replace the structural proxy backends with real engines.

The repo now includes a first exact engine for small experiments:

- determinant side:
  - exact ordinary rectangular Kronecker coefficient,
  - exact symmetric rectangular coefficient from the class-character formula.
- permanent side:
  - exact ambient plethysm coefficient,
  - exact padding-trimmed plethysm coefficient.

These are exact coefficient computations, but still surrogates for the full orbit-closure multiplicities.

The repo also now includes a first closure-aware bookkeeping layer:

- each evaluation is labeled by highest weight,
- orbit-side evidence is recorded separately on determinant and permanent sides,
- closure lower bound, upper bound, and localization status are explicitly tracked as their own fields,
- unresolved orbit-to-closure cases are marked rather than silently treated as positive closure evidence.

### Determinant-side exact work

Use Sage's symmetric-function stack with Symmetrica enabled to compute or bound:

- rectangular symmetric Kronecker coefficients,
- ordinary rectangular Kronecker coefficients as upper bounds,
- cheap stabilizer-invariant filters before exact expansion.

Expected implementation targets:

- `sage.all.Partitions`
- `sage.all.SymmetricFunctions`
- Sage's Schur-basis expansion tools
- Symmetrica-backed coefficient routines through Sage's representation-theory interfaces

### Permanent-side exact work

Use Sage for:

- plethysm expansion,
- highest-weight candidate generation,
- Schur positivity checks,
- small exact anchor computations for padded permanent surrogates.

### Exact-backend acceptance criteria

The exact Sage backend is ready when:

1. `backend-status` reports Sage available,
2. determinant-side exact calls store actual coefficient values,
3. permanent-side exact calls store exact or certified positivity outputs,
4. the rest of the pipeline runs unchanged.

## Recommended next milestones

### Milestone 2

- exact determinant-side small-size engine in Sage,
- keep permanent side as proxy.

### Milestone 3

- add permanent-side exact anchors for small plethysm cases,
- compare exact anchors against the proxy ranking.

### Milestone 4

- add batched search jobs,
- add Parquet exports,
- distribute long scans across workers.
