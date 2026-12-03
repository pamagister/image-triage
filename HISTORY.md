Changelog
=========


1.0.2 (2026-12-03)
------------------
- Fix(build): activate setuptools_scm so distributions get the tag
  version. [Paul Magister]
- Chore: keep unrelated working tree changes out of the release commit.
  [Paul Magister]
- Fix(release): build distributions with the tag version. [Paul
  Magister]
- Docs: Update HISTORY.md for release 1.0.2. [Paul Magister]
- Docs(install): document PyPI and source installation. [Paul Magister]


1.0.1 (2026-12-03)
------------------
- Docs: Update HISTORY.md for release 1.0.1. [Paul Magister]
- Ci(release): publish to PyPI with trusted publishing Refs #45. [Paul
  Magister]
- Feat(gui): replace status checkboxes with a select Refs #44. [Paul
  Magister]

  Use one shared status dropdown in the library filter bar and the preset editor. The options are All, Accepted, Rejected, Undecided and Not rejected. The All option explicitly overrides the configured hide-rejected default, and the new not_rejected filter excludes only rejected photos.
- UI inspection in AGENTS.md. [Paul Magister]
- Feat(gui): select photos in the review workspace Refs #43. [Paul
  Magister]
- Edit plan plan from v6 and v7 that failed before. [Paul Magister]
- Revert "feat(gui): select photos in the review workspace Refs #38"
  [Paul Magister]

  This reverts commit 8636381924a9c920340fd32f4befbdb9bde6eb2e.
- Revert "feat(gui): filter the current page by selection Refs #41"
  [Paul Magister]

  This reverts commit 858cca0c3b805e4165d2f712e88cf1de1888dbf9.
- Revert "feat(gui): add delayed tooltips and shared dialog close
  buttons Refs #40" [Paul Magister]

  This reverts commit c6e816cc437b005bf382f7f5dbca510dfc8c132d.
- Revert "feat(gui): add one-step selection undo Refs #42" [Paul
  Magister]

  This reverts commit 49cc6b48c96a27d941398337d752db7e2c92292d.
- Revert "docs(gui): document detail selection, selection filter and
  undo Refs #39" [Paul Magister]

  This reverts commit 9f63bef495417ecff33442dfe5c043d0c3503f11.
- Docs(gui): document detail selection, selection filter and undo Refs
  #39. [Paul Magister]
- Feat(gui): add one-step selection undo Refs #42. [Paul Magister]
- Feat(gui): add delayed tooltips and shared dialog close buttons Refs
  #40. [Paul Magister]
- Feat(gui): filter the current page by selection Refs #41. [Paul
  Magister]
- Feat(gui): select photos in the review workspace Refs #38. [Paul
  Magister]
- Add plans from v6 and v7. [Paul Magister]
- Sync AGENTS.md: Agent workflow routing. [Paul Magister]
- Add download pixabay script for example images. [Paul Magister]
- Docs(reports): add updated favicon and icon. [Paul Magister]
- Docs(develop): document playwright-cli setup Refs #37. [Paul Magister]
- Chore(gui): add playwright-cli skill for UI inspection Refs #36. [Paul
  Magister]
- Docs(gui): describe photo review and preset workflows Refs #35. [Paul
  Magister]
- Feat(gui): polish preset editor and test browser workflow Refs #35.
  [Paul Magister]
- Feat(gui): streamline photo review and keyboard decisions Refs #33.
  [Paul Magister]
- Feat(gui): navigate the current filtered photo result Refs #33. [Paul
  Magister]
- Feat(gui): suggest visually similar photos on demand Refs #34. [Paul
  Magister]
- Feat(gui): preserve filters and offer page sizes Refs #31. [Paul
  Magister]
- Fix(gui): distinguish available events and similar groups Refs #31.
  [Paul Magister]
- Feat(gui): edit and save filter presets with shared controls Refs #32.
  [Paul Magister]
- Fix(settings): roll back failed multi-file saves Refs #32. [Paul
  Magister]
- Fix(gui): preserve preset form values in browsers Refs #32. [Paul
  Magister]
- Fix(gui): repair selection profile and preset workflow Refs #30. [Paul
  Magister]
- Remove gpx examples. [Paul Magister]
- Feat(gui): centralize selection profiles and filter presets Refs #28,
  #29. [Paul Magister]

  Store all selection variants in one selections.yaml and all quick filters in one filters.yaml, seed packaged defaults into the config directory, and use the active profile for best-N. Add compact Settings editors for profiles and presets, library profile buttons, and activation checkboxes.
- Docs(plan): mark Phase 6 complete and v5 done Refs #27. [Paul
  Magister]
- Test(gui): verify two-root workflow and refresh release docs Refs #27.
  [Paul Magister]

  Add an automated two-root smoke test covering library, events, read-only jobs, settings, group compare and best-N. Update README and docs index for the v5 library workbench, central state store and completed plan.
- Docs(plan): mark Phase 5 complete Refs #26. [Paul Magister]
- Feat(gui): add events timeline and read-only jobs Refs #26. [Paul
  Magister]

  Turn Events into a card timeline with representative covers and library links. Remove manual job starts, make Jobs read-only, and add a polling header job indicator. Reorganize Settings into Library, Filters, Selection, Export, Scoring, Analysis and Advanced, with rescan hints and advanced profile/export overrides.
- Docs(plan): mark Phase 4 complete Refs #25. [Paul Magister]
- Feat(gui): make export copy-only with accepted scope Refs #25. [Paul
  Magister]

  Default exports to ~/Bilder/image-triage, ~/Images/image-triage or ~/image-triage. Force copy mode in the GUI, remove the settings link-mode selector, and add an accepted-photo export scope backed by the status filter.
- Docs(plan): mark Phase 3 complete Refs #24. [Paul Magister]
- Feat(gui): add best-N and group review Refs #24. [Paul Magister]

  Add POST /api/select-best and /api/select-group-best with add/replace modes, rejected-photo handling and background jobs above a threshold. Add a quick best-N bar, selection defaults in Settings, best-of-group selection, /compare/group/{id}, and compare actions to select/accept/reject. Treat ungrouped photos as independent best-N candidates.
- Docs(plan): mark Phase 2 complete Refs #23. [Paul Magister]
- Feat(gui): add selection review and accepted/rejected workflow Refs
  #23. [Paul Magister]

  Persist accepted/rejected decisions through overrides.keep, expose status and hide-rejected filters, add Photo.keep and status badges, and add review/status APIs plus a selection tray and review drawer. Accept/reject works for the browser-local selection and for the current filtered scope.
- Fix(gui): polish filter sidebar controls Refs #22. [Paul Magister]

  Render active filters as compact badge pills with distinct labels, values and remove affordances. Align rating and blur options on one line. Replace the paired min/max sliders with true dual-handle range sliders that keep min<=max and update both numeric readouts live.
- Docs(plan): mark Phase 1 complete Refs #22. [Paul Magister]
- Feat(gui): add filter sidebar and metric ranges Refs #22. [Paul
  Magister]

  Add a Folders/Filters sidebar, min/max metric sliders with readouts, group-size filtering, blur/group/event sorting, presets and removable filter chips. Add gui.filters settings for visible groups and the hide-rejected default, expose them in Settings, and document the new library workflow.
- Fix(gui): repair filter parsing and selection semantics Refs #21, #17.
  [Paul Magister]

  Keep event/group filters as lists, keep the folder tree complete when a root is scoped, hide single-photo groups, default to folder view, make select-all add and add de-select/clear confirmation, and preserve rating when updating keep overrides.
- Fix(gui): clear stale state after mtime-only scans Refs #20. [Paul
  Magister]
- Documentation of plans. [Paul Magister]
- Docs: record settings root feature handoff Refs #19. [Paul Magister]
- Feat(gui): manage watched roots in settings Refs #19. [Paul Magister]
- Feat(gui): keep folder tree complete with expandable multi-select.
  [Paul Magister]

  Aggregate the root folder, keep folder_counts independent of the folder selection, and render collapsible folder nodes with checkboxes for multi-folder filtering.

  Refs #18
- Fix(gui): repair folder tree root label and folder links. [Paul
  Magister]

  Label the root node with the configured root basename and accept the folder filter in folder_counts so folder tree links render instead of returning HTTP 500.

  Refs #17
- Docs: archive historical implementation plans in docs/develop. [Paul
  Magister]

  Move plan.md, plan_v2.md and plan_v3.md into docs/develop as
  plan_v1_implementation.md, plan_v2_gui_workflow.md and
  plan_v3_multi_root_library.md, fix their internal cross-references,
  and link them briefly from docs/index.md under Development.
- Docs(plan): mark plan_v3 complete. [Paul Magister]

  All six phases are implemented, tested, documented and verified by CI.

  Refs #16
- Refactor(db): use content-level photos for grouping and scoring. [Paul
  Magister]

  Grouping and scoring operate on unique digests; locations are a GUI and
  export concern. Regenerate CLI docs for the multi-root options.

  Refs #16
- Feat(gui): add folder view, location selection and settings page.
  [Paul Magister]

  Flat/folder library views, filter-aware folder counts, tri-state folder
  selection, configurable tile metadata and a central settings page. Export
  gains flat/tree layouts, deterministic collision names and optional JPEG
  re-rendering with EXIF/ICC preservation.

  Refs #16
- Feat(metrics): add absolute blur score. [Paul Magister]

  Map subject-region detail to a continuous 0..1 blur score with no dead
  zone, keep blur_kind/confidence for defect classification, and expose the
  score in CSV reports.

  Refs #16
- Feat(scan): scan multiple roots and reconcile content locations. [Paul
  Magister]

  Root de-overlap, one analysis per digest, location upsert/move, and
  missing-location reconciliation now span every watched root. Previews and
  GUI run artifacts move to the central cache.

  Refs #16
- Feat(db): add content-addressed schema v3 and locations. [Paul
  Magister]

  Photos are keyed by digest; photo_locations stores one row per watched path.
  A forward migration rebuilds v2 databases, shares metrics/ratings across
  duplicate content and keeps paths as locations.

  Refs #16
- Feat(core): add central appdata paths and layered settings. [Paul
  Magister]

  Central configuration and data now live under platform-specific appdata
  directories, with environment overrides for tests and portable installs.
  Project YAML layers over the central config; CLI overrides still win.

  Refs #16
- Next implementation stage. [Paul Magister]


1.0.0 (2026-11-12)
------------------

Fix
~~~
- Commit cache.py. [Paul Magister]

Other
~~~~~
- Docs: Update HISTORY.md for release 1.0.0. [Paul Magister]
- Docs(plan): mark plan_v2 complete. [Paul Magister]

  Refs #15
- Docs(gui): document the scan, filter, selection and export workflow.
  [Paul Magister]

  - Cover the setup screen, stale-library banner, unified scan, multi-select
    filters, selection, both export scopes and the activity page.
  - Explain the ephemeral browser-local selection and the export target rule.
  - Note that the GUI scans on first start, so no CLI run is required.

  Refs #15
- Feat(gui): export selected or filtered photos from the library. [Paul
  Magister]

  - Add browser-local selection with checkboxes, select-all-filtered, clear
    and a visible selected count; state survives filtering and pagination.
  - Add GET /api/photo-ids returning all ids matching the current filters.
  - Add an export form with target directory, default timestamped path, and
    copy/hardlink/symlink mode.
  - Export either the ticked ids or every photo matching the current filters,
    across all pages, as a background job with progress and result.
  - Reject a target inside the library root, an empty selection and an empty
    filtered result with a clear message instead of an empty export.

  Refs #15
- Feat(gui): filter the library on every metadata field. [Paul Magister]

  - Parse query parameters as strings so empty optional fields no longer
    produce a raw FastAPI 422 document; invalid values are ignored.
  - Accept multi-value filters (rating, event, group, label, blur, flags,
    camera make/model) as SQL IN clauses.
  - Add score/sharpness/aesthetic/subject ranges and explicit sort direction.
  - Rebuild the filter form with multi-select controls, Apply/Reset and a
    visible result count.
  - Render a flat tile grid with score, rating, subject sharpness, bokeh,
    blur, group, event and capture time per photo.
  - Add /api/photo-ids returning all ids matching the filters across pages.

  Refs #15
- Feat(gui): scan a library in one step and flag stale state. [Paul
  Magister]

  - Add library_status comparing files on disk with analyzed photos, reporting
    new, changed and missing counts.
  - Add a unified scan job (analyze + group/events + score) so scores and
    ratings appear without a separate select run.
  - Auto-scan an empty library and show a stale banner with a scan button.
  - Reconcile missing files after a scan and report what was removed.
  - Suppress duplicate scans while a job is active; rename Jobs to Activity.

  Refs #15
- Feat(scoring): judge sharpness on the subject, not the background.
  [Paul Magister]

  Shallow depth of field was penalised like a defect: a sharp subject in
  front of a deliberately blurred background lost sharpness points and was
  sometimes classified as defocus blur.

  - Measure subject-region sharpness from detection boxes, with a saliency
    window as fallback, and add a separate bokeh signal for subject/background
    separation.
  - Decide blur on the subject region when boxes exist; a soft background no
    longer counts as defocus blur.
  - Gate only on real motion/defocus blur with sufficient confidence, so low
    global sharpness alone never halves the score.
  - Persist the new metrics (schema v2 migration) and expose them in the JSON
    report, CSV, photo detail and analysis signature.
  - Drop the now unused blur_threshold setting.

  Refs #15
- Docs(plan): mark Phase 1 complete. [Paul Magister]

  Refs #15
- Feat(gui): serve media reliably and select the library root. [Paul
  Magister]

  - Read settings from app.state per request so a library root chosen in the
    GUI applies to every route and background job.
  - Add /setup to pick the library folder, show the active root, image count
    and state DB path, and reject a change while a job is active.
  - Send cache headers and 404s for /media instead of failing on a missing
    file.
  - Skip VCS, virtualenv, coverage, cache and IDE directories by default in
    find_images so a project root never pollutes the library.

  Refs #15
- Fix(db): allow SQLite connections across FastAPI threads. [Paul
  Magister]

  Sync endpoints and their dependency teardown run in different threadpool
  workers, so closing a request-scoped connection raised
  sqlite3.ProgrammingError and broke /media tiles. Open connections with
  check_same_thread=False and document the one-connection-per-request rule.

  Adds plan_v2.md and the Phase 1 tracking issue reference.

  Refs #15
- Docs(plan): mark GUI hardening phase complete. [Paul Magister]

  Fixes #14
- Fix(gui): harden launcher, filters and job workflows. [Paul Magister]

  Add a module entry point for python -m image_triage.gui, complete date and minimum-score filters with pagination preservation, fix export jobs to use the latest selection, report analysis progress, show stored overrides, make the events scatter lightweight, and remove obsolete sample image directories.

  Refs #14
- Feat(gui): add local FastAPI photo triage web interface. [Paul
  Magister]

  Add a FastAPI/Jinja/htmx GUI with library filters, sorting and pagination,
  photo detail and comparison, soft rating/keep/reject overrides that influence
  scoring, an event timeline with GPS scatter, and background analyze/select/export
  jobs. Add the gui command, GUI tests and documentation.

  Refs #13
- Test(quality): finish QA, build and sample-set checks. [Paul Magister]

  Prune stale previews, record the Pixabay sample set with credits, tighten the
  dependency metadata for optional GUI/GPU extras, and document the completed
  quality/build/scale checks.

  Refs #12
- Feat(models): add model registry, benchmark and scale validation.
  [Paul Magister]

  Add a SHA256-verified model registry with YOLO install/list and explicit local
  aesthetic installation, provider-aware benchmark with per-stage timings and peak
  memory, and a deterministic synthetic 6000-photo generator. Document measured
  scale performance and add registry/benchmark tests.

  Refs #11
- Test(cli): ignore ONNX runtime warnings when parsing error JSON. [Paul
  Magister]

  Refs #10
- Feat(cli): publish JSON schemas, config docs and agent contract. [Paul
  Magister]

  Add report/plan/NDJSON JSON Schemas and a schema command, document stable exit
  codes and error JSON, replace the config-cli-gui documentation generator with a
  pydantic/Typer generator, rewrite the English docs and README, and remove the
  legacy stack. make syncdocs and mkdocs build pass cleanly.

  Refs #10
- Feat(selection): add profiles, quotas, reports and export. [Paul
  Magister]

  Add YAML selection profiles with Sainte-Laguë event quotas and per-day/cluster
  caps, deterministic greedy MMR, a versioned JSON report with JSON Schema, stable
  CSV, WebP previews, original export, and select/plan/apply/export/report/run CLI
  commands. Reports are byte-identical across repeated runs on the same DB state.

  Refs #9
- Feat(grouping): add similarity groups, events and scoring. [Paul
  Magister]

  Port pHash/digest/time/embedding union-find grouping with deterministic ids,
  add time/day/GPS event detection, weighted normalized scoring with a blur gate,
  star rating rules and the score CLI with JSON output. Persist groups, events and
  scores in SQLite.

  Refs #8
- Feat(analysis): add scan, metrics, YOLO and resumable analysis. [Paul
  Magister]

  Implement header scanning with EXIF time/GPS and BLAKE3 digests, robust preview
  decoding, tile-based sharpness with defocus/motion classification, composition
  metrics, YOLO detection/embedding inference, aesthetic scoring with a heuristic
  fallback, subject rarity, corpus calibration and resumable analysis. Add scan and
  analyze CLI commands with JSON and NDJSON output.

  Refs #7
- Feat(core): add typed settings, SQLite store and CLI foundation. [Paul
  Magister]

  Replace config-cli-gui and ttkbootstrap with Typer, pydantic-settings and
  FastAPI dependencies. Add domain models, nested settings with YAML/env/CLI
  precedence, a versioned WAL SQLite schema with forward migrations, a typed
  repository, stable exit codes/output renderers and a doctor command.
  Remove the legacy modules and tests they covered.

  Refs #6
- Add plan for the next big improvements. [Paul Magister]
- Ci(image-triage): clarify required Linux check in main workflow. [Paul
  Magister]

  Refs #5
- Ci(image-triage): Linux always-on, Win/macOS opt-in via --all. [Paul
  Magister]

  - flags job detects --all opt-in from commit subject / PR title / input
  - Linux test job (make test) always runs
  - Windows/macOS test jobs only run with build_all=true
  - Release DAG: quality gate blocks release/PyPI; build-linux always,
    build-windows/build-macos only opt-in
  - Separate build-*-yml workflows consolidated into release.yml
  - setup-environment uses cached setup-uv@v10.3.3

  Refs #5
- Add AGENTS.md. [Paul Magister]
- Use uv install for readthedocs. [Paul Magister]
- XMP-Ratings und Schlagworte werden standardmäßig nicht mehr in
  Fotodateien geschrieben. Sie lassen sich weiterhin explizit über
  Settings oder CLI aktivieren; ExifTool wird nur dann benötigt. Pro
  Foto-Unterordner wird bei normalen Läufen eine .image-triage.yaml mit
  Analysewerten angelegt. Bei unverändertem BLAKE3-Hash werden diese
  wiederverwendet, bei geändertem Foto neu berechnet. Gruppierung,
  Sterne und Auswahl entstehen weiterhin mit den aktuellen Fotos und
  Einstellungen. Der Cache wird auch bei aktiviertem XMP-Schreiben
  aktualisiert; --dry-run schreibt weiterhin keine Dateien. [Paul
  Magister]


0.0.2 (2026-10-06)
------------------
- Docs: Update HISTORY.md for release 0.0.2. [Paul Magister]
- Updated pyproject.toml to remove Deptry’s deprecated setting, which
  pointed at optional-dependency groups that this project doesn’t use.
  Added a targeted exception for lxml, an intentional dependency that
  Deptry otherwise flags as unused. [Paul Magister]
- Update config-cli-gui. [Paul Magister]
- Add tests that really work with the images and rate them. [Paul
  Magister]
- Fix generate_config_docs.py: provide real app name. [Paul Magister]
- Provide real test images. [Paul Magister]
- Fix docs generation, README.md and dependencies. [Paul Magister]
- Config_cli_gui.docs. [Paul Magister]


0.0.1 (2026-10-06)
------------------
- Docs: Update HISTORY.md for release 0.0.1. [Paul Magister]
- Initial commit with code for image triage. [Paul Magister]
- ✅ Project renamed from template. [github-actions[bot]]
- Initial commit. [Paul Magister]


