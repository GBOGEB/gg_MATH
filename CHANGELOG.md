# Changelog

All notable changes to gg_MATH are recorded here. Versions follow
[Semantic Versioning 2.0.0](https://semver.org/). `release/VERSION` holds the
next release identity; the release workflow refuses to cut a version that has
no section below. Release notes are generated from the matching section.

## [0.1.0] - unreleased

First repository/source point release with a hosted evidence site (release
products A + B in the README; not an installable Python package), licensed
under the Apache License 2.0 (`LICENSE`).

The release tag is signed by the owner. To undo this release, redeploy the commit
of the tag below.

Rollback: pages-baseline-20261229

### Mathematical provider

- Coverage and negative-control proof (`release/coverage_proof.py`): enforces 90%
  statement and 80% branch coverage, and requires the tests to catch ten declared
  faults in the kernels (JADE gate H10).
- Hosted artifact QA (`hosted-artifact-qa.yml`): after a Pages deployment, compares
  every live file with this commit's build and loads each page at three screen sizes
  (JADE gate H11). The built site now gets the same checks before it is deployed.

- Graph × Matérn Gaussian-process reference (`kernels/graph_gp.py`): fixed-model
  PSD kernel construction, explicit noisy/latent holdout posteriors and
  Gaussian diagnostic scores, with analytic, SciPy and seeded synthetic
  calibration challenges. No project calibration or allocator change.

- Matrix-conditioning reference (`kernels/matrix_conditioning.py`): bounded
  Ruiz infinity-norm equilibration, measured SVD/rank diagnostics and explicit
  covariance-versus-second-moment reporting. Convergence, range, invariance
  and singularity failures stay explicit; no allocator or source authority
  is changed.

- Series calculus oracle (`kernels/series_oracle.py`): second-order
  derivatives (d1-d3) on non-uniform grids, classified stationary and
  inflection points, and trapezoid areas with positive/negative lobes split
  exactly at interpolated sign changes. Dependency-free, analytic tests.
- DW-SPM per-lane `min_scale` floors (`kernels/dw_spm.py`): hard lower bounds
  in the exact branch-and-bound allocator that force the lane's dependencies
  active, fail closed with `InfeasibleFloors` (never rescaled), and are
  reported as infeasible trials in the Monte Carlo envelope. Proven against
  exhaustive search and a scipy MILP oracle; unfloored manifests unchanged.
  The error reports the dependency-aware minimum budget (B_min,dep) in its
  message and, for callers, as attributes (`floor_cost`,
  `dependency_closure`, `dependency_cost`,
  `minimum_budget_with_dependencies`, `budget_shortfall`).
- Reference kernels in `kernels/`: matrix core (SVD, pseudoinverse, symmetric
  Jacobi eigensystem), Bradley–Terry ranking and bootstrap uncertainty, PCA
  reference, alignment, stability and subspace uncertainty, principal angles
  and generalised subspace metrics, Wilks/Pillai MANOVA reference, Wilson score
  intervals, Fisher-z/Pearson uncertainty, Monte Carlo propagation, random
  matrix theory calibration and signal detection, spectral graph methods,
  stochastic dynamics, temporal PCA receipts and state metrics, convergence
  control, right/arbitrary-triangle meta transforms and the Plotly/Matplotlib
  visual engine bridge.
- Cost-estimation and price-evaluation kernel (`kernels/cost_estimation.py`):
  escalation, capacity scaling and log-linear CER fitting with prediction
  intervals, bottom-up, factored (Lang/Hand), top-down allocation, partial-price
  extrapolation from main BOM components, correlated triangular Monte Carlo,
  accuracy/AACE 18R-97 consistency, calibration and a bidder x package price
  matrix. Data-free; documented in `docs/COST_ESTIMATION_KERNEL.md`.
- DW-SPM kernel (`kernels/dw_spm.py`): PCA retention and sign-oriented
  leverage, soft Bradley–Terry (`bradley_terry.rank_soft_wins`), fused
  priority, exact budget/precedence 3N allocation, Kahn wavefronts, Monte
  Carlo tier stability and a canonical state digest. Synthetic C1–C14
  fixture and reference manifest; audit of the source bundle in
  `docs/DW_SPM_KERNEL.md`.
- DSM + makespan kernel (`kernels/dsm_makespan.py`): dependency structure
  matrix in Kahn wave order (imports `dw_spm.kahn_waves`), CPM critical path
  and slack, greedy list schedule on m workers with a Graham-bounded makespan
  interval, and wave-barrier vs dataflow gain. Reference manifest on the
  C1–C14 fixture; documented in `docs/DSM_MAKESPAN_KERNEL.md`.
- Seed tree (`kernels/seed_tree.py`): one root seed, one independent NumPy
  `SeedSequence`/PCG64 stream per (epoch, set, replicate, duplicate) node,
  random access, stable under growth, with a replayable receipt. Use case
  `research/seed_tree_dsm_makespan.py`: C1–C14 makespan under systemic and
  lane duration uncertainty, with a variance split, a fold check, common
  random numbers and a Plotly chart; documented in `docs/SEED_TREE.md`.
- Set similarity kernel (`kernels/set_similarity.py`): word tokens and
  CRC-32 k-shingles, Jaccard / overlap / containment, seeded MinHash
  (SplitMix64 coefficients, pre-mixed features), LSH banding into candidate
  pairs with the S-curve probability, and union-find clusters. Documented in
  `docs/SET_SIMILARITY_KERNEL.md`.
- Plane geometry kernel (`kernels/plane_geometry.py`): SVG transform parsing
  and affine compose/apply, bounding box, point-in-box with tolerance,
  point-to-box and point-to-segment distance, endpoint snap (smallest touching
  box) and marker-direction projection. Documented in
  `docs/PLANE_GEOMETRY_KERNEL.md`.
- W5a numerical hygiene: LAPACK-oracle regressions for the reference kernels,
  portability fixes and Windows CI.

### Missions and federation contracts

- LM-10 signal stack, W2–W5 temporal PCA/subspace geometry, H05 typed
  relational bridge, W260 BD-260.2/.3/.4 uncertainty receipts.
- Grandmission I-B temporal PCA federation with measured GM-I-A multi-clock
  readiness (statistical gates held).
- QPS math wormhole P4 contract, N5 spectral PCA/ANOVA/MANOVA provider,
  dependency-SPINE peer census, G3A/G3P convergence and observed dashboards,
  W13 GoGREEN travel card, M02B and W3-10 fleet receipts.

### Research

- Synthetic consolidation pilot (`research/consolidation_lab.py`) with an
  interactive Plotly dashboard, method information cards and a typed method
  dependency graph.
- Method application cards (`research/MATH_METHOD_APPLICATION_CARDS_v1.yaml`):
  schema for where and how a method card is applied (data, thresholds, window,
  explicit inference rules, narrative and verdict), with a synthetic example in
  `examples/` that the convergence kernel reproduces. Filled cards with project
  data stay with the consumer.

### Release infrastructure

- Exact-SHA release gate: canonical runtime (`.python-version`,
  `requirements-release.txt`, transitive lock `release/constraints-release.txt`)
  with a fail-closed runtime census; complete pytest inventory with JUnit and
  coverage; a test-file census that rejects files neither collected by pytest
  nor run as a mission proof; a mission-proof census that executes every
  repository-local workflow proof and accounts for every workflow entrypoint.
- Governed GitHub Pages site (`/`, `/status/`, `/methods/`,
  `/research/consolidation/`, `/lm10/w3/`, `/grandmission-i-b/`, `/receipts/`,
  `/qa/`) with `release-manifest.json` and `SHA256SUMS` binding every file to
  the source SHA.
- Publication path: Pages deploy → byte-exact deployed readback with browser QA
  → annotated tag at the exact SHA → GitHub Release with a deterministic site
  bundle and `RELEASE_SHA256SUMS` → release readback → `RELEASE_DEPLOYED`.

### Authority boundary

All evidence is mathematical/synthetic provider evidence. The release carries
`authority_transfer: false` and `formal_credit_delta: 0`; it creates no QPS
engineering acceptance, threshold authority or ranking authority.
