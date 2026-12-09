# Plan: Top-5 Improvements (Usability, Features, Performance, Architecture)

Created: 2026-12-09 · Mode: autopilot · One GitHub issue per phase.

## Objective and desired outcome

Analysis of the codebase (CLI + FastAPI/Jinja GUI, SQLite repository, analysis
pipeline) found ~10 improvement candidates. The five with the best
impact/effort/risk ratio are implemented here, one phase each:

| # | Improvement | Category | Evidence |
|---|-------------|----------|----------|
| 1 | Grouping: pre-normalized embeddings + same-component skip | Performance | `grouping/similarity.py:66-87` recomputes norms per pair; O(n·window) with no skip for already-unioned pairs |
| 2 | Repository: batch-load detections/embeddings (kill N+1) | Performance | `db/repository.py:728-745` per-photo queries inside `_row_to_photo`, called per row by `list_photos`/`all_photos` |
| 3 | `--dry-run` for `export` and `apply` CLI commands | Usability / safety | `cli/commands/export.py`, `apply.py` write files with no preview; contrast pipeline `run --no-export` |
| 4 | Extract GUI job runner + selection bonus into shared modules | Architecture | `gui/app.py` (1773 lines) holds `_run_job`, `_selection_pool`; keep-bonus `+0.05/-0.10` duplicated in `scoring/score.py:apply_overrides` |
| 5 | Recover interrupted GUI jobs on startup + remove dead code | Robustness | `gui/app.py` jobs run on daemon threads; a restart leaves jobs stuck in `running` forever; dead no-op in `export/export.py:41-44` |

## Scope, constraints and explicit non-goals

- Mandatory: the five items above, with tests, keeping all existing behavior
  (group ids, scores, exported files, GUI endpoints) identical unless stated.
- Non-goals / deferred: full split of `gui/app.py` into route modules, GUI
  auth/CSRF and accessibility audit, `run --dry-run` (analysis inherently
  writes the DB; `run --no-export` already covers the export half),
  BK-tree/k-d-tree similarity indexing, enabling mypy repo-wide.
- Constraints: default branch `main`; Conventional Commits with `Refs #N`;
  never edit generated artifacts (`config.yaml`, `docs/usage/*.md`,
  `README.md`) directly — run `make syncdocs` only if CLI surface docs are
  generated from it and change; preserve pre-existing working-tree changes
  (`.idea/`, `.serena/`, `reports/` — untracked, untouched).

## Architecture and decisions

- **Grouping (P1):** behavior-preserving optimization only. Pre-normalize
  embeddings once (zero-norm → `None`, as today), and skip pairs already in
  the same union-find component. No change to similarity thresholds or
  ordering, so group ids are unchanged.
- **Repository (P2):** add a batch path: list-returning methods fetch
  detections/embeddings for all page ids with two `IN (...)` queries and
  pass them into `_row_to_photo(..., detections=..., embedding=...)`.
  Single-photo methods keep the per-photo path. Chunk the `IN` list
  (e.g. 500 ids) to stay below SQLite variable limits.
- **Dry-run (P3):** new pure `plan_export(...)` in `export/export.py`
  returning planned `(source, target, action)` entries without touching the
  filesystem (no `mkdir`, no writes); `export_photos` keeps its signature
  and behavior. CLI `--dry-run` on `export`/`apply` prints the plan
  (human + JSON modes) and exits 0 without writing. Collision naming must
  match the real export exactly (same `_flat_target`/`_tree_target` logic,
  factored so both paths share it).
- **GUI extraction (P4):** move `_run_job` verbatim to `gui/jobs.py`
  (`run_job`), move the keep/accept bonus to one shared helper in
  `scoring/score.py` used by both `apply_overrides` and the GUI selection
  pool. `gui/app.py` imports/re-exports for compatibility; no route,
  template, or response changes.
- **Job recovery (P5):** `Repository.fail_interrupted_jobs()` marks
  `running` jobs `failed` with an "interrupted by server restart" error;
  called once when the GUI app is created. Remove the dead no-op block in
  `_tree_target`. No auto-retry (jobs are not safely resumable).

## Phase 1: Grouping performance `[x]` — Refs #47

**Objective:** Grouping two similar bursts no longer recomputes embedding
norms per pair and skips comparisons between photos already connected.

- [x] P1-W01: Pre-normalize embeddings once in `group_photos`; skip pairs
      whose roots are already equal; add a regression test asserting
      identical group ids vs. the previous algorithm on a synthetic burst
      (hash-similar + embedding-similar + duplicate photos).
- [x] P1-W02: Add a benchmark-style test/smoke check (N≈600 in-window
      photos) proving the optimized loop completes materially faster and
      returns the same grouping; no wall-clock assertion in CI (count
      comparisons via a counter seam or just correctness + suite speed).

**Acceptance criteria**

- Group ids unchanged for all existing grouping tests and the new burst test.
- No per-pair `np.linalg.norm` calls remain in the inner loop.

**Phase gate:** `uv run pytest tests/test_grouping_scoring.py -q` green.

## Phase 2: Repository N+1 elimination `[x]` — Refs #48

**Objective:** Library listing cost no longer scales with 2 extra SQL
queries per photo.

- [x] P2-W01: Batch-fetch detections and embeddings for list results
      (`list_photos`, `all_photos`, selection-run listing) with chunked
      `IN` queries; single-photo lookups unchanged.
- [x] P2-W02: Test that detections/embeddings are identical to the
      per-photo path (ordering included) and a query-count regression test
      (e.g. via `connection.set_trace_callback`) bounding queries for a
      page of photos.

**Acceptance criteria**

- `test_gui.py` / `test_library_ui.py` pagination & detail tests green.
- Query count for a list page is O(1) in page size (detections+embeddings).

**Phase gate:** `uv run pytest tests/test_core.py tests/test_multi_root.py tests/test_library_ui.py -q` green.

## Phase 3: `--dry-run` for export / apply `[x]` — Refs #49

**Objective:** Users can preview exactly which files `export` and `apply`
would write, where, and how (copy/hardlink/symlink/re-render), without
writing anything.

- [x] P3-W01: Add `plan_export(...)` to `export/export.py` sharing target
      resolution with `export_photos`; remove no filesystem effects
      (assert output dir not created / no files in tests).
- [x] P3-W02: Add `--dry-run` to CLI `export` and `apply` (human and
      `--json` output: count, mode, per-file source/target/action);
      update CLI contract tests. Run `make syncdocs` if generated CLI docs
      change, and include the regenerated files.

**Acceptance criteria**

- `image-triage export --dry-run` / `apply --dry-run` exit 0, write
  nothing, and list the same targets a real run produces (verified by a
  test comparing dry-run plan against an actual export into a temp dir).
- Real (non-dry-run) behavior unchanged; collision naming identical.

**Phase gate:** `uv run pytest tests/test_cli_contract.py tests/test_selection_report.py -q` green.

## Phase 4: GUI extraction (jobs + shared keep-bonus) `[x]` — Refs #50

**Objective:** `gui/app.py` shrinks; job execution lives in `gui/jobs.py`;
the keep/accept score adjustment exists exactly once.

- [x] P4-W01: Move `_run_job` to `gui/jobs.py` as `run_job`, preserving
      behavior byte-for-byte (progress updates, error capture); `app.py`
      imports it; thread call sites unchanged.
- [x] P4-W02: Extract `adjust_score_for_keep(photo)` (or equivalent) in
      `scoring/score.py`; use it from `apply_overrides` and
      `_selection_pool`; delete the duplicated bonus code in the GUI.

**Acceptance criteria**

- GUI endpoint tests (`test_gui.py`, selection tests) green without
  modification to expectations.
- `grep -rn "0.05" src/image_triage/gui/ src/image_triage/scoring/` shows
  the keep-bonus constants in exactly one place.

**Phase gate:** `uv run pytest tests/test_gui.py tests/test_selection_report.py -q` green.

## Phase 5: Interrupted-job recovery + dead code `[x]` — Refs #51

**Objective:** After a GUI restart, jobs killed mid-flight are visibly
`failed` (not eternally `running`), and the export dead-code block is gone.

- [x] P5-W01: Add `Repository.fail_interrupted_jobs()`; call it from
      `create_app()`; test: seed a `running` job, create the app, assert it
      is `failed` with an interruption message; a `pending`/completed job
      is untouched.
- [x] P5-W02: Remove the dead no-op block in `_tree_target`
      (`export/export.py:41-44`); export tests green.

**Acceptance criteria**

- Restart simulation test green; no `running` job survives app creation.
- `make lint` and full `make test` green.

**Phase gate:** Full suite green; smoke-check GUI starts
(`uv run pytest tests/test_gui.py -q` at minimum).

## Acceptance criteria and verification expectations (overall)

- All existing tests pass unchanged in expectation (new tests added per
  phase); `make lint` green; `make test` green at each phase boundary.
- Each phase: one coherent Conventional Commit referencing its phase
  issue, pushed to `main`, CI green before starting the next phase.
- Repository commands: `uv run pytest <paths> -q`, `make lint`,
  `make test`, `make fmt` (note: `make fmt` also runs `make syncdocs`).

## Dependencies, risks and unresolved questions

- Order: P1 and P2 are independent perf work (either order); P3 shares
  `export.py` target logic with P5-W02 (dead code) — P3 first is fine since
  P5 only deletes a no-op nearby; P4 touches `gui/app.py` job code that P5
  builds on, so P4 before P5.
- Risks: grouping optimization subtly changing results (mitigated by
  equivalence test); batch `IN` query variable limits (mitigated by
  chunking); dry-run plan diverging from real export (mitigated by shared
  target resolution + comparison test); GUI extraction breaking endpoints
  (mitigated by verbatim move + TestClient suite); CI flakiness (max two
  repair cycles per autopilot rules).
- Open questions: none blocking. Deferred ideas (full GUI split, auth/a11y,
  mypy, `run --dry-run`) are explicitly out of scope above.

## Progress / Handoff

- **Mode:** autopilot
- **Plan:** `docs/plans/2026-12-09-improvements.md`
- **Completed:** P1 (6bc060e), P2 (f9f7db9), P3 (0e8773f), P4 (073ff97),
  P5 (this commit, Refs #51; `fail_interrupted_jobs()` marks only `running`
  jobs failed on app creation — `pending` deliberately untouched)
- **Active:** none — all five phases complete
- **Next:** — (deferred ideas in Scope remain open: full GUI route split,
  auth/a11y audit, mypy wiring, `run --dry-run`)
- **Relevant files:** `src/image_triage/grouping/similarity.py` (21-93),
  `src/image_triage/db/repository.py` (708-745, 1055-1143),
  `src/image_triage/export/export.py` (37-129),
  `src/image_triage/cli/commands/export.py`, `apply.py`,
  `src/image_triage/gui/app.py` (350-573), `src/image_triage/scoring/score.py` (105-129)
- **Decisions:** top-5 chosen by impact/effort/risk (see table); grouping
  and dry-run are behavior-preserving; GUI split limited to jobs module +
  shared bonus (full route split deferred).
- **Blockers:** none. Pre-existing untracked `.idea/`, `.serena/`,
  `reports/` must stay out of commits.
- **Last verified:** 2026-12-09, P5 (main-agent re-run): `make lint` clean,
  `pytest tests/ --ignore=tests/test_browser_review.py -q` 158 passed.
  Browser test excluded locally (Firefox timing, flaky in CI once — green
  on rerun for P1). CI pending for this commit.
- **Context status:** clean — plan complete; each phase ran in a fresh
  subagent session with handoff-only context transfer.
